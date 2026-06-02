#!/usr/bin/env python3

"""
VolanX™ API Module - FIXED OCO VERSION
Developed by Wavervanir International LLC
"""

import os
import json
import time
import threading
import logging
import requests
from typing import Dict, List, Optional
from datetime import datetime, timedelta, date
from collections import deque
from dotenv import load_dotenv

load_dotenv()


class WavervanirAPI:
    """Manages API connections with PROPER OCO orders using offsets."""

    def __init__(self):
        self.logger = logging.getLogger("WavervanirAPI")

        # Trader2B Setup
        self.trader2b_api_key = os.getenv("TRADER2B_API_KEY")
        self.base_url = os.getenv("API_BASE_URL", "https://waf.trader2b.com/automatedTrades")
        if not self.trader2b_api_key:
            raise ValueError("TRADER2B_API_KEY not found in .env file")

        # Polygon.io Setup
        self.polygon_api_key = os.getenv("POLYGON_API_KEY")
        if not self.polygon_api_key:
            self.logger.warning("POLYGON_API_KEY not found - using fallback data")
            self.polygon_api_key = None

        # Rate Limiting
        self.rate_limit_lock = threading.Lock()
        self.polygon_requests_per_minute = 5
        self.request_timestamps = deque()
        self.last_polygon_request = 0

        # Initialize Polygon client
        self.polygon_client = None
        if self.polygon_api_key:
            try:
                from polygon import RESTClient
                self.polygon_client = RESTClient(api_key=self.polygon_api_key)
                self.logger.info("✅ Polygon.io client initialized")
            except ImportError:
                self.logger.warning("polygon-api-client not installed, using REST API")
            except Exception as e:
                self.logger.error(f"Polygon client error: {e}")

        self.session = requests.Session()
        self.positions_cache = []
        self.positions_cache_time = 0

        # Track pending OCO orders
        self.pending_oco_orders = {}  # symbol -> order details

        # Cache for recent prices
        self.price_cache = {}  # symbol -> (price, timestamp)
        self.price_cache_duration = 30  # seconds

    def _wait_for_rate_limit(self):
        """Ensures we don't exceed API rate limits."""
        with self.rate_limit_lock:
            current_time = time.time()

            # Minimum 12 seconds between Polygon requests (5 per minute)
            time_since_last = current_time - self.last_polygon_request
            if time_since_last < 12:
                wait_time = 12 - time_since_last
                self.logger.info(f"Rate limit: waiting {wait_time:.1f}s")
                time.sleep(wait_time)

            self.last_polygon_request = time.time()

    def place_order(self, symbol: str, side: str, quantity: int,
                    order_type: str = "Market", price: float = None,
                    tp_offset: float = None, sl_offset: float = None) -> Dict:
        """
        Places order with PROPER OCO using OFFSETS as required by Trader2B

        CRITICAL: Trader2B requires:
        1. Side must be exactly "Buy" or "Sell" (case-sensitive)
        2. OCO orders use timeInForce: "OCO"
        3. Pass OFFSETS not absolute prices
        4. Offsets are based on FILL PRICE not expected price
        """
        try:
            # Validate inputs
            if quantity <= 0:
                return {"error": "Invalid quantity"}

            # CRITICAL FIX 1: Proper case-sensitive side values
            if side.upper() in ["BUY", "LONG"]:
                api_side = "Buy"  # Exact case required
            elif side.upper() in ["SELL"]:
                api_side = "Sell"  # For closing longs
            elif side.upper() in ["SHORT"]:
                api_side = "Short"  # For opening shorts
            else:
                api_side = "Buy"  # Default

            headers = {
                "X-API-Key": self.trader2b_api_key,
                "Content-Type": "application/json"
            }

            # Build the order payload
            main_payload = {
                "symbol": symbol.upper(),
                "side": api_side,  # Proper case
                "quantity": int(quantity),
                "orderType": "Market"
            }

            # CRITICAL FIX 2: OCO orders with OFFSETS
            if tp_offset and sl_offset:
                # Use OCO timeInForce for bracket orders
                main_payload["timeInForce"] = "OCO"

                # CRITICAL: These must be OFFSETS from fill price
                # Ensure they are positive values
                main_payload["takeProfitOffset"] = round(abs(tp_offset), 2)
                main_payload["stopLossOffset"] = round(abs(sl_offset), 2)

                self.logger.info(f"📊 Placing OCO order: {api_side} {quantity} {symbol}")
                self.logger.info(f"   TP Offset: ${main_payload['takeProfitOffset']:.2f}")
                self.logger.info(f"   SL Offset: ${main_payload['stopLossOffset']:.2f}")
                self.logger.info(f"   Note: Actual TP/SL based on FILL PRICE")
            else:
                # Regular market order without OCO
                main_payload["timeInForce"] = "Day"
                self.logger.info(f"Placing market order: {api_side} {quantity} {symbol}")

            # Log the payload for debugging
            self.logger.debug(f"Order payload: {json.dumps(main_payload, indent=2)}")

            # Place the order
            response = requests.post(
                f"{self.base_url}/orders",
                headers=headers,
                json=main_payload,
                timeout=20
            )

            # Log response for debugging
            self.logger.debug(f"Response status: {response.status_code}")
            self.logger.debug(f"Response body: {response.text[:500]}")

            if response.status_code != 200:
                error_msg = f"Order failed: {response.status_code}"

                # Parse error message from API
                try:
                    error_json = response.json()
                    if 'message' in error_json:
                        error_msg += f" - {error_json['message']}"
                        self.logger.error(f"API Error: {error_json['message']}")

                        # Check for specific error about enum values
                        if "Invalid enum values" in error_json['message']:
                            self.logger.error("CRITICAL: Check side value and orderType!")
                            self.logger.error(f"Sent side: '{api_side}'")
                            self.logger.error(f"Sent orderType: '{main_payload['orderType']}'")
                except:
                    error_msg += f" - {response.text[:200]}"

                self.logger.error(error_msg)
                return {"error": error_msg}

            result = response.json()
            order_id = result.get('orderId', 'Unknown')

            self.logger.info(f"✅ Order placed successfully: {order_id}")

            # Track OCO order details
            if tp_offset and sl_offset:
                self.pending_oco_orders[symbol] = {
                    'order_id': order_id,
                    'side': api_side,
                    'quantity': quantity,
                    'tp_offset': tp_offset,
                    'sl_offset': sl_offset,
                    'timestamp': datetime.now()
                }

                # Calculate expected prices for logging (if we have a price estimate)
                if price and price > 0:
                    if api_side in ["Buy", "Short"]:
                        expected_tp = price + tp_offset
                        expected_sl = price - sl_offset
                    else:  # Sell
                        expected_tp = price - tp_offset
                        expected_sl = price + sl_offset

                    self.logger.info(f"📈 OCO ORDER EXPECTATIONS for {symbol}:")
                    self.logger.info(f"   If filled at ${price:.2f}:")
                    self.logger.info(f"   → Take Profit: ${expected_tp:.2f}")
                    self.logger.info(f"   → Stop Loss: ${expected_sl:.2f}")
                    self.logger.info(f"   R:R Ratio: {(tp_offset / sl_offset):.1f}:1")

            # Cache the price if provided
            if price and price > 0:
                self.price_cache[symbol] = (price, time.time())

            return result

        except requests.exceptions.Timeout:
            self.logger.error("Order timeout - check position manually!")
            return {"error": "Timeout"}
        except Exception as e:
            self.logger.error(f"Order exception: {e}")
            return {"error": str(e)}

    def verify_oco_execution(self, symbol: str) -> bool:
        """Verify OCO orders were properly created"""
        try:
            time.sleep(2)  # Give broker time to process

            orders = self.get_orders()
            symbol_orders = [o for o in orders if o.get('symbol') == symbol]

            # Check for OCO linked orders
            has_oco = any(
                o.get('timeInForce') == 'OCO' or
                o.get('orderType') in ['TP', 'SL']
                for o in symbol_orders
            )

            if has_oco:
                self.logger.info(f"✅ OCO orders confirmed for {symbol}")
                return True
            else:
                # Check if we have separate stop and limit orders
                has_stop = any('stop' in str(o.get('orderType', '')).lower() for o in symbol_orders)
                has_limit = any('limit' in str(o.get('orderType', '')).lower() for o in symbol_orders)

                if has_stop or has_limit:
                    self.logger.info(f"⚠️ Found separate orders for {symbol} (Stop: {has_stop}, Limit: {has_limit})")
                else:
                    self.logger.warning(f"❌ No OCO orders found for {symbol}")

                return has_stop and has_limit

        except Exception as e:
            self.logger.error(f"Error verifying OCO: {e}")
            return False

    def get_current_price(self, symbol: str) -> Optional[float]:
        """Get current market price for a symbol"""
        try:
            # Check cache first
            if symbol in self.price_cache:
                cached_price, cached_time = self.price_cache[symbol]
                if time.time() - cached_time < self.price_cache_duration:
                    return cached_price

            # Try to get from positions
            positions = self.get_positions()
            for pos in positions:
                if pos.get('symbol') == symbol:
                    price = pos.get('currentPrice') or pos.get('avgPrice')
                    if price and price > 0:
                        self.price_cache[symbol] = (price, time.time())
                        return price

            # Try to get from Polygon if available
            if self.polygon_client:
                try:
                    trades = self.polygon_client.get_last_trade(symbol)
                    if trades and hasattr(trades, 'price'):
                        price = float(trades.price)
                        self.price_cache[symbol] = (price, time.time())
                        return price
                except Exception as e:
                    self.logger.debug(f"Polygon price fetch failed for {symbol}: {e}")

            # REST API fallback
            if self.polygon_api_key:
                try:
                    url = f"https://api.polygon.io/v2/last/trade/{symbol}"
                    params = {'apiKey': self.polygon_api_key}
                    response = requests.get(url, params=params, timeout=5)

                    if response.status_code == 200:
                        data = response.json()
                        if 'results' in data and 'p' in data['results']:
                            price = float(data['results']['p'])
                            self.price_cache[symbol] = (price, time.time())
                            return price
                except Exception as e:
                    self.logger.debug(f"REST API price fetch failed: {e}")

            return None

        except Exception as e:
            self.logger.error(f"Error getting price for {symbol}: {e}")
            return None

    def get_polygon_historical_data(self, symbol: str, interval: str = "5m", period: str = "7d") -> List[Dict]:
        """Gets historical data with proper error handling and fallback."""

        # If no API key, return mock data
        if not self.polygon_api_key:
            return self._get_mock_data(symbol)

        # Apply rate limiting
        self._wait_for_rate_limit()

        try:
            # Use Polygon REST API directly if client not available
            if not self.polygon_client:
                return self._get_polygon_rest_data(symbol, interval, period)

            # Use polygon client
            self.logger.info(f"Fetching {symbol} data from Polygon.io...")

            # Parse period
            days = 7
            if period.endswith('d'):
                days = int(period[:-1])

            today = date.today()
            date_to = today
            date_from = today - timedelta(days=days)

            # Parse interval
            multiplier = 5
            if interval == "1m":
                multiplier = 1
            elif interval == "15m":
                multiplier = 15

            # Fetch data
            aggs = self.polygon_client.get_aggs(
                ticker=symbol,
                multiplier=multiplier,
                timespan="minute",
                from_=date_from.strftime('%Y-%m-%d'),
                to=date_to.strftime('%Y-%m-%d'),
                limit=5000
            )

            if aggs:
                data = []
                for agg in aggs:
                    data.append({
                        'timestamp': agg.timestamp,
                        'open': agg.open,
                        'high': agg.high,
                        'low': agg.low,
                        'close': agg.close,
                        'volume': agg.volume
                    })
                self.logger.info(f"✅ Got {len(data)} bars for {symbol}")

                # Cache the latest price
                if data:
                    latest_price = data[-1]['close']
                    self.price_cache[symbol] = (latest_price, time.time())

                return data

        except Exception as e:
            self.logger.error(f"Polygon error for {symbol}: {e}")

        # Return mock data as fallback
        return self._get_mock_data(symbol)

    def _get_polygon_rest_data(self, symbol: str, interval: str, period: str) -> List[Dict]:
        """Direct REST API call to Polygon."""
        try:
            days = 7
            if period.endswith('d'):
                days = int(period[:-1])

            multiplier = 5
            if interval == "1m":
                multiplier = 1
            elif interval == "15m":
                multiplier = 15

            date_to = date.today()
            date_from = date_to - timedelta(days=days)

            url = f"https://api.polygon.io/v2/aggs/ticker/{symbol}/range/{multiplier}/minute/{date_from}/{date_to}"
            params = {
                'apiKey': self.polygon_api_key,
                'limit': 5000,
                'sort': 'asc'
            }

            response = requests.get(url, params=params, timeout=10)

            if response.status_code == 200:
                data = response.json()
                results = data.get('results', [])

                formatted_data = []
                for bar in results:
                    formatted_data.append({
                        'timestamp': bar.get('t', 0),
                        'open': bar.get('o', 0),
                        'high': bar.get('h', 0),
                        'low': bar.get('l', 0),
                        'close': bar.get('c', 0),
                        'volume': bar.get('v', 0)
                    })

                if formatted_data:
                    latest_price = formatted_data[-1]['close']
                    self.price_cache[symbol] = (latest_price, time.time())

                self.logger.info(f"✅ REST API: Got {len(formatted_data)} bars for {symbol}")
                return formatted_data
            else:
                self.logger.error(f"Polygon REST API error: {response.status_code}")

        except Exception as e:
            self.logger.error(f"REST API error: {e}")

        return self._get_mock_data(symbol)

    def _get_mock_data(self, symbol: str) -> List[Dict]:
        """Generate mock data for testing when API is unavailable."""
        import numpy as np

        base_prices = {
            'SPY': 450, 'QQQ': 380, 'AAPL': 175, 'TSLA': 250,
            'NVDA': 500, 'MSFT': 420, 'AMD': 140, 'META': 350
        }

        base_price = base_prices.get(symbol, 100)
        data = []

        current_time = int(time.time() * 1000)

        for i in range(100):
            price = base_price * (1 + np.random.normal(0, 0.002))

            data.append({
                'timestamp': current_time - (i * 300000),  # 5 min intervals
                'open': price * (1 + np.random.normal(0, 0.001)),
                'high': price * (1 + abs(np.random.normal(0, 0.002))),
                'low': price * (1 - abs(np.random.normal(0, 0.002))),
                'close': price,
                'volume': int(np.random.uniform(1000000, 5000000))
            })

        data.reverse()  # Oldest first

        if data:
            self.price_cache[symbol] = (data[-1]['close'], time.time())

        self.logger.info(f"📊 Using mock data for {symbol} (100 bars)")
        return data

    def get_positions(self, force_fresh: bool = False) -> List[Dict]:
        """Gets current positions with caching."""
        current_time = time.time()

        # Use cache if recent
        if not force_fresh and (current_time - self.positions_cache_time) < 15:
            return self.positions_cache

        try:
            headers = {"X-API-Key": self.trader2b_api_key}
            response = requests.get(
                f"{self.base_url}/positions",
                headers=headers,
                params={"onlyOpenPositions": "true"},
                timeout=20
            )

            if response.status_code == 200:
                data = response.json()
                positions = data.get('symbolPositions', [])

                # Update cache
                self.positions_cache = positions
                self.positions_cache_time = current_time

                # Log positions with P&L
                for pos in positions:
                    symbol = pos.get('symbol')
                    qty = pos.get('quantity', 0)
                    avg_price = pos.get('avgPrice', 0)
                    current_price = pos.get('currentPrice', 0)

                    # Cache position prices
                    if symbol and current_price > 0:
                        self.price_cache[symbol] = (current_price, current_time)

                    if qty != 0 and avg_price > 0 and current_price > 0:
                        if qty > 0:  # Long
                            pnl = (current_price - avg_price) * qty
                            pnl_pct = ((current_price - avg_price) / avg_price) * 100
                        else:  # Short
                            pnl = (avg_price - current_price) * abs(qty)
                            pnl_pct = ((avg_price - current_price) / avg_price) * 100

                        # Check if OCO orders are in place
                        if symbol in self.pending_oco_orders:
                            self.verify_oco_execution(symbol)

                return positions
            else:
                self.logger.error(f"Get positions failed: {response.status_code}")

        except Exception as e:
            self.logger.error(f"Get positions error: {e}")

        return self.positions_cache

    def get_orders(self) -> List[Dict]:
        """Gets open orders."""
        try:
            headers = {"X-API-Key": self.trader2b_api_key}
            response = requests.get(
                f"{self.base_url}/orders",
                headers=headers,
                timeout=20
            )

            if response.status_code == 200:
                orders = response.json().get('orders', [])

                # Log OCO orders for verification
                for order in orders:
                    if order.get('timeInForce') == 'OCO':
                        self.logger.debug(
                            f"OCO order found: {order.get('symbol')} - {order.get('orderType')}")

                return orders

        except Exception as e:
            self.logger.error(f"Get orders error: {e}")

        return []

    def cancel_order(self, order_id: str) -> bool:
        """Cancels an order."""
        try:
            headers = {"X-API-Key": self.trader2b_api_key}
            response = requests.delete(
                f"{self.base_url}/orders/{order_id}",
                headers=headers,
                timeout=20
            )

            if response.status_code == 200:
                self.logger.info(f"✅ Order {order_id} cancelled")
                return True

        except Exception as e:
            self.logger.error(f"Cancel order error: {e}")

        return False

    def get_account_info(self) -> Dict:
        """Gets account information."""
        try:
            headers = {"X-API-Key": self.trader2b_api_key}
            response = requests.get(
                f"{self.base_url}/account",
                headers=headers,
                timeout=20
            )

            if response.status_code == 200:
                return response.json()

        except Exception as e:
            self.logger.error(f"Get account error: {e}")

        return {}

    def emergency_close_position(self, symbol: str) -> bool:
        """Emergency close a specific position at market"""
        try:
            positions = self.get_positions()
            position = next((p for p in positions if p.get('symbol') == symbol), None)

            if not position:
                self.logger.warning(f"No position found for {symbol}")
                return False

            quantity = position.get('quantity', 0)
            if quantity == 0:
                return False

            # Determine exit side
            exit_side = 'Sell' if quantity > 0 else 'Buy'
            exit_quantity = abs(quantity)

            self.logger.error(f"🚨 EMERGENCY CLOSING {symbol}: {exit_side} {exit_quantity} shares")

            # Place market order to close (no OCO for emergency exits)
            result = self.place_order(
                symbol=symbol,
                side=exit_side,
                quantity=exit_quantity,
                order_type='Market'
            )

            if result and 'error' not in result:
                self.logger.info(f"✅ Emergency exit placed for {symbol}")
                # Remove from tracking
                if symbol in self.pending_oco_orders:
                    del self.pending_oco_orders[symbol]
                return True
            else:
                self.logger.error(
                    f"❌ Emergency exit failed for {symbol}: {result.get('error') if result else 'Unknown'}")
                return False

        except Exception as e:
            self.logger.error(f"Emergency close error for {symbol}: {e}")
            return False
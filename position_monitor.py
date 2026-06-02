#!/usr/bin/env python3

"""
VolanX™ Position Monitor Module - FIXED EOD TIMER VERSION
Developed by Wavervanir International LLC
=====================================================
Comprehensive position monitoring and exit management system
FIXED: Corrected EOD monitoring timer to use config values properly
"""

import logging
import asyncio
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
import time

# Placeholder for the new ProfitManager logic
class ProfitManager:
    """Handles scaled exits and profit-taking strategies."""
    def __init__(self, logger):
        self.logger = logger

    async def check_profit_targets(self, symbol: str, position: Dict, pnl_pct: float):
        """
        Placeholder for checking profit targets.
        In a real implementation, this would handle scaled exits.
        """
        self.logger.info(f"[PROFIT_MGR] Checking profit targets for {symbol} at {pnl_pct:.2f}%")
        # In a real scenario, you might place a partial exit order here.
        # For now, it does nothing to prevent unintended exits.
        pass

class PositionMonitor:
    """Advanced position monitoring and exit management system"""

    def __init__(self, api, config, risk_manager, market_data):
        self.api = api
        self.config = config
        self.risk_manager = risk_manager
        self.market_data = market_data
        self.logger = logging.getLogger("PositionMonitor")
        self.profit_manager = ProfitManager(self.logger) # Initialize Profit Manager

        # Position tracking
        self.active_positions = {}  # symbol -> position data
        self.position_entries = {}  # symbol -> entry order data
        self.position_exits = {}  # symbol -> exit order data
        self.position_pnl = {}  # symbol -> P&L tracking
        self.breakeven_stops = {} # symbol -> breakeven price

        # Exit order tracking
        self.pending_exits = {}  # symbol -> exit order info
        self.failed_exits = defaultdict(int)  # symbol -> failure count
        self.exit_retry_limits = 3

        # Time tracking
        self.position_open_times = {}  # symbol -> open timestamp
        self.last_check_time = {}  # symbol -> last check timestamp

        # Monitoring flags
        self.monitoring_active = False
        self.emergency_exit_triggered = False

        # Configuration
        self.check_interval = 5.0  # Check positions every 5 seconds
        self.exit_check_interval = 2.0  # Check exits more frequently
        self.eod_warning_minutes = 15  # Warn 15 min before close
        self.eod_force_close_minutes = 5  # Force close 5 min before close

        # Trailing stop tracking
        self.trailing_stops = {}  # symbol -> trailing stop data
        self.highest_prices = {}  # symbol -> highest price since entry (for longs)
        self.lowest_prices = {}  # symbol -> lowest price since entry (for shorts)

        # Statistics
        self.exits_executed = 0
        self.exits_failed = 0
        self.oco_failures = 0

    async def start_monitoring(self):
        """Start the position monitoring loop"""
        self.monitoring_active = True
        self.logger.info("[MONITOR] Position monitoring started")

        # Create monitoring tasks
        tasks = [
            asyncio.create_task(self.position_monitoring_loop()),
            asyncio.create_task(self.exit_monitoring_loop()),
            asyncio.create_task(self.eod_monitoring_loop()),
            asyncio.create_task(self.trailing_stop_loop())
        ]

        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            self.logger.info("[MONITOR] Monitoring tasks cancelled")
        except Exception as e:
            self.logger.error(f"[MONITOR] Monitoring error: {e}")

    def stop_monitoring(self):
        """Stop position monitoring"""
        self.monitoring_active = False
        self.logger.info("[MONITOR] Position monitoring stopped")

    async def position_monitoring_loop(self):
        """Main position monitoring loop"""
        while self.monitoring_active:
            try:
                # Get current positions from API
                positions = await asyncio.to_thread(self.api.get_positions)

                if positions:
                    await self.process_positions(positions)

                # Check for stale positions (no updates)
                await self.check_stale_positions()

                # Sleep before next check
                await asyncio.sleep(self.check_interval)

            except Exception as e:
                self.logger.error(f"[MONITOR] Position monitoring error: {e}")
                await asyncio.sleep(self.check_interval)

    async def process_positions(self, positions: List[Dict]):
        """Process current positions and check for exit conditions"""
        current_symbols = set()

        for position in positions:
            symbol = position.get('symbol', 'Unknown')
            if symbol == 'Unknown':
                continue

            current_symbols.add(symbol)
            quantity = position.get('quantity', 0)
            side = 'LONG' if quantity > 0 else 'SHORT'
            entry_price = position.get('avgPrice', 0)
            current_price = position.get('currentPrice', 0)

            # Update position tracking
            if symbol not in self.active_positions:
                self.logger.info(f"[NEW] New position detected: {symbol} {side} {abs(quantity)} @ ${entry_price:.2f}")
                self.active_positions[symbol] = position
                self.position_open_times[symbol] = datetime.now()

                # Initialize tracking
                if side == 'LONG':
                    self.highest_prices[symbol] = current_price
                else:
                    self.lowest_prices[symbol] = current_price

            else:
                # Update existing position
                self.active_positions[symbol] = position

                # Update high/low tracking
                if side == 'LONG':
                    self.highest_prices[symbol] = max(self.highest_prices.get(symbol, current_price), current_price)
                else:
                    self.lowest_prices[symbol] = min(self.lowest_prices.get(symbol, current_price), current_price)

            # Calculate P&L
            if quantity != 0 and entry_price > 0 and current_price > 0:
                if side == 'LONG':
                    pnl = (current_price - entry_price) * abs(quantity)
                    pnl_pct = ((current_price - entry_price) / entry_price) * 100
                else:
                    pnl = (entry_price - current_price) * abs(quantity)
                    pnl_pct = ((entry_price - current_price) / entry_price) * 100

                self.position_pnl[symbol] = {
                    'pnl': pnl,
                    'pnl_pct': pnl_pct,
                    'current_price': current_price
                }

                # Check exit conditions
                await self.check_exit_conditions(symbol, position, pnl, pnl_pct)

            self.last_check_time[symbol] = datetime.now()

        # Check for closed positions
        closed_symbols = set(self.active_positions.keys()) - current_symbols
        for symbol in closed_symbols:
            self.logger.info(f"[CLOSED] Position closed: {symbol}")
            await self.cleanup_position(symbol)

    async def check_exit_conditions(self, symbol: str, position: Dict, pnl: float, pnl_pct: float):
        """Check exit conditions with tighter stops and profit-taking"""
        quantity = position.get('quantity', 0)
        side = 'LONG' if quantity > 0 else 'SHORT'
        entry_price = position.get('avgPrice', 0)
        current_price = position.get('currentPrice', 0)

        # Skip if exit already pending
        if symbol in self.pending_exits:
            return

        # 1. BREAKEVEN STOP
        if pnl_pct >= 0.2:  # Once we hit 0.2% profit
            if symbol not in self.breakeven_stops:
                self.logger.info(f"🔒 {symbol}: Moving stop to breakeven at ${entry_price:.2f}")
                self.breakeven_stops[symbol] = entry_price

        # Check if breakeven stop is hit
        if symbol in self.breakeven_stops:
            breakeven_price = self.breakeven_stops[symbol]
            if (side == 'LONG' and current_price <= breakeven_price) or \
               (side == 'SHORT' and current_price >= breakeven_price):
                await self.execute_exit(symbol, position, "BREAKEVEN_STOP", f"Breakeven stop hit at ${current_price:.2f}")
                return

        # 2. QUICK PROFIT TAKING
        if pnl_pct >= 0.3:  # Take profits quickly
            await self.profit_manager.check_profit_targets(symbol, position, pnl_pct)

        # 3. TIGHTER HARD STOP
        if pnl_pct <= -0.2:  # Changed from -0.5%
            exit_reason = f"STOP LOSS: {pnl_pct:.2f}%"
            exit_type = "STOP_LOSS"
            await self.execute_exit(symbol, position, exit_type, exit_reason)
            return

        # 4. Check configured stop loss from entry
        if symbol in self.position_entries:
            stop_loss = self.position_entries[symbol].get('stop_loss', 0)
            if stop_loss > 0:
                if (side == 'LONG' and current_price <= stop_loss) or \
                   (side == 'SHORT' and current_price >= stop_loss):
                    exit_reason = f"Configured stop loss hit: ${current_price:.2f}"
                    await self.execute_exit(symbol, position, "STOP_LOSS", exit_reason)
                    return

        # 5. Check configured take profit from entry
        if symbol in self.position_entries:
            take_profit = self.position_entries[symbol].get('take_profit', 0)
            if take_profit > 0:
                if (side == 'LONG' and current_price >= take_profit) or \
                   (side == 'SHORT' and current_price <= take_profit):
                    exit_reason = f"Configured take profit hit: ${current_price:.2f}"
                    await self.execute_exit(symbol, position, "TAKE_PROFIT", exit_reason)
                    return

    async def execute_exit(self, symbol: str, position: Dict, exit_type: str, reason: str):
        """Execute position exit with IMMEDIATE market order"""
        try:
            quantity = position.get('quantity', 0)
            if quantity == 0:
                return

            # Determine exit side (opposite of position)
            exit_side = 'SELL' if quantity > 0 else 'BUY'
            exit_quantity = abs(quantity)

            # Mark as pending
            self.pending_exits[symbol] = {
                'side': exit_side,
                'quantity': exit_quantity,
                'type': exit_type,
                'reason': reason,
                'attempt_time': datetime.now(),
                'attempts': 0
            }

            self.logger.warning(f"🚨 [EXIT] IMMEDIATE {exit_type} for {symbol}: {exit_side} {exit_quantity} shares")
            self.logger.warning(f"   Reason: {reason}")

            # CRITICAL: Place MARKET order for immediate exit
            result = await asyncio.to_thread(
                self.api.place_order,
                symbol=symbol,
                side=exit_side,
                quantity=exit_quantity,
                order_type="Market"  # Always use market for emergency exits
            )

            if result and 'error' not in result:
                self.logger.info(f"✅ [EXIT] Exit order placed for {symbol}: {result.get('orderId', 'Unknown')}")
                self.exits_executed += 1

                # Track exit order
                self.position_exits[symbol] = {
                    'order_id': result.get('orderId'),
                    'exit_type': exit_type,
                    'exit_time': datetime.now(),
                    'pnl': self.position_pnl.get(symbol, {}).get('pnl', 0)
                }

                # Update risk manager P&L
                if self.risk_manager and symbol in self.position_pnl:
                    pnl = self.position_pnl[symbol]['pnl']
                    is_win = pnl > 0
                    self.risk_manager.update_pnl(pnl, is_win, symbol)

                # Cancel any pending OCO orders for this symbol
                if hasattr(self.api, 'cancel_oco_orders'):
                    self.api.cancel_oco_orders(symbol)

            else:
                error_msg = result.get('error', 'Unknown error') if result else 'No response'
                self.logger.error(f"❌ [EXIT] Exit failed for {symbol}: {error_msg}")
                self.exits_failed += 1
                self.failed_exits[symbol] += 1

                # UPDATE: More aggressive retry
                self.pending_exits[symbol]['attempts'] += 1

                # Retry immediately for emergency stops
                if exit_type in ['EMERGENCY_STOP', 'NO_STOP_EMERGENCY', 'STOP_LOSS'] and self.failed_exits[symbol] < 5:
                    self.logger.error(f"🔄 [EXIT] RETRYING FAILED EXIT for {symbol}")
                    await asyncio.sleep(1)  # Brief pause
                    # Remove from pending to allow immediate retry
                    del self.pending_exits[symbol]
                elif self.failed_exits[symbol] >= self.exit_retry_limits:
                    self.logger.error(f"🚨 [EXIT] MAX RETRIES REACHED FOR {symbol} - MANUAL INTERVENTION REQUIRED")


        except Exception as e:
            self.logger.error(f"[EXIT] Exception executing exit for {symbol}: {e}")
            self.exits_failed += 1
            if symbol in self.pending_exits:
                del self.pending_exits[symbol]

    async def exit_monitoring_loop(self):
        """Monitor pending exits and verify execution"""
        while self.monitoring_active:
            try:
                # Check pending exits
                for symbol in list(self.pending_exits.keys()):
                    exit_info = self.pending_exits[symbol]
                    elapsed = (datetime.now() - exit_info['attempt_time']).total_seconds()

                    # Check if exit completed (position closed)
                    if symbol not in self.active_positions:
                        self.logger.info(f"[EXIT] ✅ Exit confirmed for {symbol}")
                        del self.pending_exits[symbol]
                        continue

                    # Timeout and retry
                    if elapsed > 30:  # 30 second timeout
                        self.logger.warning(f"[EXIT] Exit timeout for {symbol}, retrying...")
                        del self.pending_exits[symbol]
                        # Will be retried in next position check

                await asyncio.sleep(self.exit_check_interval)

            except Exception as e:
                self.logger.error(f"[EXIT] Exit monitoring error: {e}")
                await asyncio.sleep(self.exit_check_interval)

    async def eod_monitoring_loop(self):
        """Monitor for end-of-day position closing - FIXED VERSION"""
        while self.monitoring_active:
            try:
                now = datetime.now()

                # FIXED: Use config values directly for market close time
                if hasattr(self.config, 'market_close_hour'):
                    market_close = now.replace(
                        hour=self.config.market_close_hour,
                        minute=self.config.market_close_minute,
                        second=0,
                        microsecond=0
                    )
                else:
                    # Fallback to default Pacific Time close (1:00 PM PT = 4:00 PM ET)
                    market_close = now.replace(
                        hour=13,  # 1:00 PM PT
                        minute=0,
                        second=0,
                        microsecond=0
                    )
                    self.logger.warning("[EOD] Using default market close time 1:00 PM PT")

                minutes_to_close = (market_close - now).total_seconds() / 60

                # Warning phase
                if 0 < minutes_to_close <= self.eod_warning_minutes:
                    if minutes_to_close <= self.eod_force_close_minutes:
                        # Force close all positions
                        if self.active_positions and not self.emergency_exit_triggered:
                            self.logger.warning(
                                f"[EOD] FORCE CLOSING ALL POSITIONS - {minutes_to_close:.1f} min to close")
                            await self.close_all_positions("EOD_FORCE_CLOSE")
                            self.emergency_exit_triggered = True
                    else:
                        # Warning only
                        if self.active_positions:
                            self.logger.warning(
                                f"[EOD] Warning: {len(self.active_positions)} positions open - {minutes_to_close:.1f} min to close")

                # Reset flag after market close
                if minutes_to_close < 0 or minutes_to_close > 60:
                    self.emergency_exit_triggered = False

                # Check every 30 seconds during market hours
                await asyncio.sleep(30)

            except Exception as e:
                self.logger.error(f"[EOD] EOD monitoring error: {e}")
                await asyncio.sleep(30)

    async def trailing_stop_loop(self):
        """Monitor and update trailing stops"""
        while self.monitoring_active:
            try:
                for symbol, position in self.active_positions.items():
                    # Check if trailing stop should be activated
                    if symbol not in self.trailing_stops:
                        await self.check_trailing_stop_activation(symbol, position)
                    else:
                        # Update trailing stop
                        await self.update_trailing_stop(symbol, position)

                await asyncio.sleep(3)  # Check every 3 seconds

            except Exception as e:
                self.logger.error(f"[TRAIL] Trailing stop error: {e}")
                await asyncio.sleep(3)

    async def check_trailing_stop_activation(self, symbol: str, position: Dict):
        """Check if trailing stop should be activated"""
        if not hasattr(self.config, 'trailing_stop_enabled') or not self.config.trailing_stop_enabled:
            return

        quantity = position.get('quantity', 0)
        if quantity == 0:
            return

        side = 'LONG' if quantity > 0 else 'SHORT'
        entry_price = position.get('avgPrice', 0)
        current_price = position.get('currentPrice', 0)

        if entry_price <= 0 or current_price <= 0:
            return

        # Calculate profit percentage
        if side == 'LONG':
            profit_pct = ((current_price - entry_price) / entry_price)
        else:
            profit_pct = ((entry_price - current_price) / entry_price)

        activation_threshold = getattr(self.config, 'trailing_stop_activation', 0.003)  # 0.3%

        if profit_pct >= activation_threshold:
            trailing_distance = getattr(self.config, 'trailing_stop_distance', 0.002)  # 0.2%

            if side == 'LONG':
                stop_price = current_price * (1 - trailing_distance)
            else:
                stop_price = current_price * (1 + trailing_distance)

            self.trailing_stops[symbol] = {
                'activated': True,
                'stop_price': stop_price,
                'highest_price': current_price if side == 'LONG' else None,
                'lowest_price': current_price if side == 'SHORT' else None,
                'side': side
            }

            self.logger.info(f"[TRAIL] Trailing stop activated for {symbol} at ${stop_price:.2f}")

    async def update_trailing_stop(self, symbol: str, position: Dict):
        """Update trailing stop price"""
        if symbol not in self.trailing_stops:
            return

        trailing_data = self.trailing_stops[symbol]
        current_price = position.get('currentPrice', 0)

        if current_price <= 0:
            return

        side = trailing_data['side']
        trailing_distance = getattr(self.config, 'trailing_stop_distance', 0.002)

        if side == 'LONG':
            # Update if price went higher
            if trailing_data['highest_price'] is None or current_price > trailing_data['highest_price']:
                trailing_data['highest_price'] = current_price
                new_stop = current_price * (1 - trailing_distance)

                # Only move stop up, never down
                if new_stop > trailing_data['stop_price']:
                    trailing_data['stop_price'] = new_stop
                    self.logger.debug(f"[TRAIL] Updated trailing stop for {symbol} to ${new_stop:.2f}")

        else:  # SHORT
            # Update if price went lower
            if trailing_data['lowest_price'] is None or current_price < trailing_data['lowest_price']:
                trailing_data['lowest_price'] = current_price
                new_stop = current_price * (1 + trailing_distance)

                # Only move stop down, never up
                if new_stop < trailing_data['stop_price']:
                    trailing_data['stop_price'] = new_stop
                    self.logger.debug(f"[TRAIL] Updated trailing stop for {symbol} to ${new_stop:.2f}")

    async def check_stale_positions(self):
        """Check for positions that haven't been updated recently"""
        stale_threshold = 300  # 5 minutes
        current_time = datetime.now()

        for symbol, last_check in self.last_check_time.items():
            if symbol in self.active_positions:
                elapsed = (current_time - last_check).total_seconds()
                if elapsed > stale_threshold:
                    self.logger.warning(f"[STALE] Position {symbol} hasn't been updated for {elapsed:.0f} seconds")

                    # Try to get fresh price data
                    rt_price = await asyncio.to_thread(self.market_data.get_real_time_price, symbol)
                    if rt_price:
                        # Update position with fresh price
                        if symbol in self.active_positions:
                            self.active_positions[symbol]['currentPrice'] = rt_price['last']
                            self.logger.info(f"[STALE] Updated {symbol} price to ${rt_price['last']:.2f}")

    async def close_all_positions(self, reason: str = "MANUAL"):
        """Close all open positions immediately"""
        self.logger.warning(f"[CLOSE_ALL] Closing all {len(self.active_positions)} positions - Reason: {reason}")

        close_tasks = []
        for symbol, position in self.active_positions.items():
            # Create exit task for each position
            task = asyncio.create_task(self.execute_exit(symbol, position, reason, f"Close all: {reason}"))
            close_tasks.append(task)

        # Wait for all exits to complete
        if close_tasks:
            await asyncio.gather(*close_tasks, return_exceptions=True)

        self.logger.info(f"[CLOSE_ALL] Initiated exit for {len(close_tasks)} positions")

    async def emergency_exit(self, symbol: Optional[str] = None):
        """Emergency exit for specific position or all positions"""
        if symbol:
            if symbol in self.active_positions:
                self.logger.warning(f"[EMERGENCY] Emergency exit for {symbol}")
                await self.execute_exit(symbol, self.active_positions[symbol], "EMERGENCY", "Manual emergency exit")
            else:
                self.logger.warning(f"[EMERGENCY] No position found for {symbol}")
        else:
            self.logger.warning("[EMERGENCY] Emergency exit for ALL positions")
            await self.close_all_positions("EMERGENCY_EXIT")

    async def cleanup_position(self, symbol: str):
        """Clean up position data after close"""
        # Remove from tracking
        if symbol in self.active_positions: del self.active_positions[symbol]
        if symbol in self.position_pnl: del self.position_pnl[symbol]
        if symbol in self.position_open_times: del self.position_open_times[symbol]
        if symbol in self.highest_prices: del self.highest_prices[symbol]
        if symbol in self.lowest_prices: del self.lowest_prices[symbol]
        if symbol in self.trailing_stops: del self.trailing_stops[symbol]
        if symbol in self.pending_exits: del self.pending_exits[symbol]
        if symbol in self.position_entries: del self.position_entries[symbol]
        if symbol in self.position_exits: del self.position_exits[symbol]
        if symbol in self.breakeven_stops: del self.breakeven_stops[symbol]


        # Reset failure counter
        if symbol in self.failed_exits:
            del self.failed_exits[symbol]

        self.logger.debug(f"[CLEANUP] Position data cleaned for {symbol}")

    def track_entry(self, symbol: str, trade_setup: Dict):
        """Track entry order details for position"""
        self.position_entries[symbol] = {
            'entry_price': trade_setup.get('entry_price'),
            'stop_loss': trade_setup.get('stop_loss'),
            'take_profit': trade_setup.get('take_profit'),
            'trade_type': trade_setup.get('signal_type', 'unknown'),
            'entry_time': datetime.now()
        }
        self.logger.debug(f"[TRACK] Entry tracked for {symbol}: {self.position_entries[symbol]}")

    def get_position_stats(self) -> Dict:
        """Get current position monitoring statistics"""
        return {
            'active_positions': len(self.active_positions),
            'pending_exits': len(self.pending_exits),
            'trailing_stops_active': len([t for t in self.trailing_stops.values() if t['activated']]),
            'exits_executed': self.exits_executed,
            'exits_failed': self.exits_failed,
            'oco_failures': self.oco_failures,
            'total_pnl': sum(p.get('pnl', 0) for p in self.position_pnl.values()),
            'positions': {
                symbol: {
                    'side': 'LONG' if pos.get('quantity', 0) > 0 else 'SHORT',
                    'quantity': abs(pos.get('quantity', 0)),
                    'entry': pos.get('avgPrice', 0),
                    'current': pos.get('currentPrice', 0),
                    'pnl': self.position_pnl.get(symbol, {}).get('pnl', 0),
                    'pnl_pct': self.position_pnl.get(symbol, {}).get('pnl_pct', 0),
                    'has_trailing': symbol in self.trailing_stops
                }
                for symbol, pos in self.active_positions.items()
            }
        }

    def verify_oco_orders(self, symbol: str) -> bool:
        """Verify OCO orders are working for a position"""
        try:
            # Get open orders for the symbol
            orders = self.api.get_orders()

            symbol_orders = [o for o in orders if o.get('symbol') == symbol and o.get('status') in ['NEW', 'PENDING']]

            # Check for stop loss and take profit orders
            has_stop = any('stop' in str(o.get('orderType', '')).lower() for o in symbol_orders)
            has_tp = any('limit' in str(o.get('orderType', '')).lower() for o in symbol_orders)

            if not (has_stop or has_tp):
                self.logger.warning(f"[OCO] No exit orders found for {symbol} - OCO may have failed")
                self.oco_failures += 1
                return False

            return True

        except Exception as e:
            self.logger.error(f"[OCO] Error verifying OCO orders for {symbol}: {e}")
            return False
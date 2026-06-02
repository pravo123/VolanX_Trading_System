#!/usr/bin/env python3

"""
VolanX™ Market Data Module - Polygon.io Professional API Edition
Developed by Wavervanir International LLC
=====================================================
- Uses the official Polygon.io client for all market data.
- Provides stable and reliable data fetching without rate limits.
"""

import time
import logging
import pandas as pd
from typing import Dict, Optional, List
from api import WavervanirAPI


class VolanXMarketData:
    """Manages market data using the professional Polygon.io API."""

    def __init__(self, api: WavervanirAPI):
        self.api = api
        self.logger = logging.getLogger("VolanX.Data")
        self.historical_cache = {}
        self.cache_duration_seconds = 120  # 2-minute cache

    def get_historical_data(self, symbol: str, period: str = "1d", interval: str = "5m") -> pd.DataFrame:
        """Fetches and processes historical data from the Polygon.io API."""
        cache_key = f"{symbol}_{period}_{interval}"
        current_time = time.time()

        # Check cache for recent, valid data
        if cache_key in self.historical_cache:
            df, cache_time = self.historical_cache[cache_key]
            if current_time - cache_time < self.cache_duration_seconds:
                self.logger.debug(f"Using cached Polygon.io data for {symbol}")
                return df

        try:
            # Call the function in our API module that uses the official client
            api_data = self.api.get_polygon_historical_data(symbol, interval, period)

            if not api_data:
                self.logger.warning(f"No data returned from Polygon.io API for {symbol}.")
                return pd.DataFrame()

            df = pd.DataFrame(api_data)

            # --- FIX: Update the rename map to match the official client's output ---
            # The client uses full attribute names ('timestamp', 'open', etc.), not abbreviations.
            rename_map = {
                'timestamp': 'Timestamp', 'open': 'Open', 'high': 'High',
                'low': 'Low', 'close': 'Close', 'volume': 'Volume'
            }
            df.rename(columns=rename_map, inplace=True)

            if 'Timestamp' not in df.columns:
                self.logger.error(f"Critical: 'Timestamp' column not in Polygon.io response for {symbol}.")
                return pd.DataFrame()

            # Convert Unix timestamp (in milliseconds from Polygon) to a datetime index
            df['Timestamp'] = pd.to_datetime(df['Timestamp'], unit='ms')
            df.set_index('Timestamp', inplace=True)

            # Ensure all financial data are numeric types
            for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')

            df.dropna(inplace=True)

            if df.empty:
                self.logger.warning(f"Data for {symbol} was empty after processing.")
                return pd.DataFrame()

            # Store the clean, processed DataFrame in the cache
            self.historical_cache[cache_key] = (df, current_time)
            self.logger.info(f"Successfully processed {len(df)} data points for {symbol} from Polygon.io.")
            return df

        except Exception as e:
            self.logger.error(f"Failed to process Polygon.io data for {symbol}: {e}", exc_info=True)
            return pd.DataFrame()

    def get_real_time_price(self, symbol: str) -> Optional[Dict]:
        """Gets the latest price from the most recent historical candle."""
        try:
            # Use 1-minute interval to get the most recent price data
            hist_data = self.get_historical_data(symbol, "1d", "1m")
            if not hist_data.empty:
                latest_candle = hist_data.iloc[-1]
                return {
                    "last": float(latest_candle['Close']),
                    "volume": int(latest_candle['Volume']),
                    "timestamp": hist_data.index[-1].to_pydatetime()
                }
        except Exception as e:
            self.logger.error(f"Could not get real-time price for {symbol}: {e}")

        return None

    def clear_cache(self):
        """Clears the historical data cache."""
        self.historical_cache.clear()
        self.logger.info("Market data cache cleared.")
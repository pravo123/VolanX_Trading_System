#!/usr/bin/env python3

"""
VolanX™ Market Scanner & Auto-Configuration System
Developed by Wavervanir International LLC
=====================================================
Scans entire market for opportunities and auto-tunes config.py
"""

import os
import sys
import json
import logging
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import customtkinter as ctk
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
import threading
import time
import requests
from dotenv import load_dotenv

load_dotenv()

# Configure CustomTkinter
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")


@dataclass
class MarketOpportunity:
    """Represents a trading opportunity"""
    symbol: str
    price: float
    volume: int
    relative_volume: float
    price_change_pct: float
    volatility: float
    rsi: float
    signal_strength: float
    signal_type: str
    sector: str
    market_cap: str
    recommendation: str
    risk_level: str
    expected_move: float
    confidence: float


@dataclass
class MarketConditions:
    """Current market conditions"""
    timestamp: datetime
    market_trend: str  # 'bullish', 'bearish', 'neutral'
    volatility_regime: str  # 'low', 'normal', 'high', 'extreme'
    vix_level: float
    spy_trend: str
    volume_analysis: str
    sector_leaders: List[str]
    sector_laggards: List[str]
    breadth: float  # % advancing
    fear_greed_index: int  # 0-100
    recommended_strategy: str
    risk_adjustment: float


class MarketScanner:
    """Core market scanning engine"""

    def __init__(self):
        self.logger = logging.getLogger("MarketScanner")

        # API Setup
        self.polygon_api_key = os.getenv("POLYGON_API_KEY")
        if self.polygon_api_key:
            try:
                from polygon import RESTClient
                self.polygon_client = RESTClient(api_key=self.polygon_api_key)
                self.logger.info("✅ Polygon API connected")
            except:
                self.polygon_client = None
                self.logger.warning("Polygon client initialization failed")
        else:
            self.polygon_client = None
            self.logger.warning("No Polygon API key found")

        # Market universe
        self.sectors = {
            'Technology': ['AAPL', 'MSFT', 'NVDA', 'META', 'GOOGL', 'AMD', 'INTC', 'CRM', 'ADBE', 'NFLX'],
            'Financial': ['JPM', 'BAC', 'WFC', 'GS', 'MS', 'C', 'AXP', 'BLK', 'SCHW', 'COF'],
            'Healthcare': ['JNJ', 'UNH', 'PFE', 'ABBV', 'TMO', 'MRK', 'LLY', 'CVS', 'ABT', 'DHR'],
            'Consumer': ['AMZN', 'TSLA', 'WMT', 'HD', 'MCD', 'NKE', 'SBUX', 'TGT', 'LOW', 'COST'],
            'Energy': ['XOM', 'CVX', 'COP', 'SLB', 'EOG', 'PXD', 'MPC', 'PSX', 'VLO', 'OXY'],
            'Industrial': ['BA', 'CAT', 'HON', 'UPS', 'RTX', 'LMT', 'DE', 'GE', 'MMM', 'EMR']
        }

        # ETFs for market analysis
        self.market_etfs = {
            'SPY': 'S&P 500',
            'QQQ': 'Nasdaq',
            'IWM': 'Russell 2000',
            'DIA': 'Dow Jones',
            'VIX': 'Volatility',
            'GLD': 'Gold',
            'TLT': 'Bonds',
            'DXY': 'Dollar',
            'USO': 'Oil',
            'ARKK': 'Innovation'
        }

        # Scanning parameters
        self.min_volume = 1000000
        self.min_price = 5.0
        self.max_price = 1000.0
        self.min_relative_volume = 1.5
        self.volatility_threshold = 0.02

        # Cache
        self.cache = {}
        self.cache_duration = 300  # 5 minutes

    def scan_entire_market(self, progress_callback=None) -> Tuple[List[MarketOpportunity], MarketConditions]:
        """Scan the entire market for opportunities"""
        self.logger.info("🚀 Starting comprehensive market scan...")

        opportunities = []
        total_symbols = sum(len(symbols) for symbols in self.sectors.values())
        current = 0

        # First, analyze market conditions
        market_conditions = self.analyze_market_conditions()

        # Scan each sector
        for sector, symbols in self.sectors.items():
            self.logger.info(f"📊 Scanning {sector} sector...")

            for symbol in symbols:
                current += 1
                if progress_callback:
                    progress_callback(current, total_symbols, f"Scanning {symbol}...")

                opportunity = self.analyze_symbol(symbol, sector, market_conditions)
                if opportunity and opportunity.signal_strength >= 0.6:
                    opportunities.append(opportunity)

                # Rate limit protection
                time.sleep(0.2)

        # Sort by signal strength
        opportunities.sort(key=lambda x: x.signal_strength, reverse=True)

        self.logger.info(f"✅ Scan complete: Found {len(opportunities)} opportunities")

        return opportunities, market_conditions

    def analyze_market_conditions(self) -> MarketConditions:
        """Analyze overall market conditions"""
        self.logger.info("🔍 Analyzing market conditions...")

        try:
            # Get SPY data for overall market
            spy_data = self.get_stock_data('SPY')

            if spy_data is None or spy_data.empty:
                return self.get_default_conditions()

            # Calculate market trend
            sma_20 = spy_data['close'].rolling(20).mean().iloc[-1]
            sma_50 = spy_data['close'].rolling(50).mean().iloc[-1]
            current_price = spy_data['close'].iloc[-1]

            if current_price > sma_20 > sma_50:
                market_trend = 'bullish'
                spy_trend = 'uptrend'
            elif current_price < sma_20 < sma_50:
                market_trend = 'bearish'
                spy_trend = 'downtrend'
            else:
                market_trend = 'neutral'
                spy_trend = 'sideways'

            # Get VIX for volatility
            vix_level = 20.0  # Default
            try:
                vix_data = self.get_stock_data('UVXY')  # VIX proxy
                if vix_data is not None and not vix_data.empty:
                    vix_level = vix_data['close'].iloc[-1]
            except:
                pass

            # Determine volatility regime
            if vix_level < 15:
                volatility_regime = 'low'
            elif vix_level < 25:
                volatility_regime = 'normal'
            elif vix_level < 35:
                volatility_regime = 'high'
            else:
                volatility_regime = 'extreme'

            # Volume analysis
            volume_ratio = spy_data['volume'].iloc[-1] / spy_data['volume'].rolling(20).mean().iloc[-1]
            if volume_ratio > 1.5:
                volume_analysis = 'high_volume'
            elif volume_ratio < 0.7:
                volume_analysis = 'low_volume'
            else:
                volume_analysis = 'normal_volume'

            # Calculate breadth (simplified)
            advancing = 0
            declining = 0
            for symbols in self.sectors.values():
                for symbol in symbols[:3]:  # Sample 3 from each sector
                    try:
                        data = self.get_stock_data(symbol)
                        if data is not None and not data.empty:
                            if data['close'].iloc[-1] > data['close'].iloc[-2]:
                                advancing += 1
                            else:
                                declining += 1
                    except:
                        pass

            breadth = (advancing / (advancing + declining) * 100) if (advancing + declining) > 0 else 50

            # Fear & Greed Index (simplified)
            fear_greed_index = self.calculate_fear_greed(market_trend, vix_level, breadth)

            # Determine strategy based on conditions
            if volatility_regime == 'low' and market_trend == 'bullish':
                recommended_strategy = 'aggressive_long'
                risk_adjustment = 1.2
            elif volatility_regime == 'high' and market_trend == 'bearish':
                recommended_strategy = 'defensive_short'
                risk_adjustment = 0.7
            elif volatility_regime == 'extreme':
                recommended_strategy = 'cash_preserve'
                risk_adjustment = 0.3
            else:
                recommended_strategy = 'balanced'
                risk_adjustment = 1.0

            # Find sector leaders/laggards
            sector_performance = self.analyze_sector_performance()
            sector_leaders = sector_performance['leaders']
            sector_laggards = sector_performance['laggards']

            return MarketConditions(
                timestamp=datetime.now(),
                market_trend=market_trend,
                volatility_regime=volatility_regime,
                vix_level=vix_level,
                spy_trend=spy_trend,
                volume_analysis=volume_analysis,
                sector_leaders=sector_leaders,
                sector_laggards=sector_laggards,
                breadth=breadth,
                fear_greed_index=fear_greed_index,
                recommended_strategy=recommended_strategy,
                risk_adjustment=risk_adjustment
            )

        except Exception as e:
            self.logger.error(f"Market analysis error: {e}")
            return self.get_default_conditions()

    def analyze_symbol(self, symbol: str, sector: str, market_conditions: MarketConditions) -> Optional[
        MarketOpportunity]:
        """Analyze individual symbol for opportunities"""
        try:
            # Get stock data
            data = self.get_stock_data(symbol)
            if data is None or data.empty or len(data) < 50:
                return None

            current_price = data['close'].iloc[-1]
            current_volume = data['volume'].iloc[-1]

            # Skip if doesn't meet basic criteria
            if current_price < self.min_price or current_price > self.max_price:
                return None
            if current_volume < self.min_volume:
                return None

            # Calculate indicators
            # RSI
            rsi = self.calculate_rsi(data['close'])

            # Relative Volume
            avg_volume = data['volume'].rolling(20).mean().iloc[-1]
            relative_volume = current_volume / avg_volume if avg_volume > 0 else 1

            # Price change
            price_change_pct = ((current_price - data['close'].iloc[-2]) / data['close'].iloc[-2] * 100)

            # Volatility (ATR-based)
            atr = self.calculate_atr(data)
            volatility = (atr / current_price) if current_price > 0 else 0

            # Moving averages
            sma_20 = data['close'].rolling(20).mean().iloc[-1]
            sma_50 = data['close'].rolling(50).mean().iloc[-1] if len(data) >= 50 else sma_20

            # Generate signals
            signals = []

            # RSI signals
            if rsi < 30:
                signals.append(('oversold', 0.8))
            elif rsi > 70:
                signals.append(('overbought', 0.7))

            # Volume spike
            if relative_volume > 2.0:
                signals.append(('volume_spike', 0.75))

            # Trend signals
            if current_price > sma_20 > sma_50:
                signals.append(('uptrend', 0.7))
            elif current_price < sma_20 < sma_50:
                signals.append(('downtrend', 0.65))

            # Breakout signals
            high_20 = data['high'].rolling(20).max().iloc[-1]
            low_20 = data['low'].rolling(20).min().iloc[-1]

            if current_price >= high_20 * 0.98:
                signals.append(('breakout_up', 0.85))
            elif current_price <= low_20 * 1.02:
                signals.append(('breakout_down', 0.85))

            if not signals:
                return None

            # Calculate overall signal strength
            best_signal = max(signals, key=lambda x: x[1])
            signal_type = best_signal[0]
            signal_strength = best_signal[1]

            # Adjust for market conditions
            if market_conditions.market_trend == 'bullish' and 'up' in signal_type:
                signal_strength *= 1.1
            elif market_conditions.market_trend == 'bearish' and 'down' in signal_type:
                signal_strength *= 1.1

            # Determine recommendation
            if signal_type in ['oversold', 'breakout_up', 'uptrend'] and market_conditions.market_trend != 'bearish':
                recommendation = 'BUY'
                expected_move = volatility * 2
            elif signal_type in ['overbought', 'breakout_down',
                                 'downtrend'] and market_conditions.market_trend != 'bullish':
                recommendation = 'SELL'
                expected_move = -volatility * 2
            else:
                recommendation = 'WATCH'
                expected_move = 0

            # Risk level
            if volatility > 0.05 or market_conditions.volatility_regime == 'extreme':
                risk_level = 'HIGH'
            elif volatility > 0.03 or market_conditions.volatility_regime == 'high':
                risk_level = 'MEDIUM'
            else:
                risk_level = 'LOW'

            # Market cap classification
            if current_price * current_volume > 10000000000:
                market_cap = 'LARGE'
            elif current_price * current_volume > 2000000000:
                market_cap = 'MID'
            else:
                market_cap = 'SMALL'

            # Confidence score
            confidence = signal_strength * 0.6
            if relative_volume > 1.5:
                confidence += 0.1
            if market_conditions.market_trend == 'bullish' and recommendation == 'BUY':
                confidence += 0.15
            elif market_conditions.market_trend == 'bearish' and recommendation == 'SELL':
                confidence += 0.15
            else:
                confidence += 0.05

            confidence = min(confidence, 0.95)

            return MarketOpportunity(
                symbol=symbol,
                price=round(current_price, 2),
                volume=int(current_volume),
                relative_volume=round(relative_volume, 2),
                price_change_pct=round(price_change_pct, 2),
                volatility=round(volatility, 4),
                rsi=round(rsi, 1),
                signal_strength=round(signal_strength, 3),
                signal_type=signal_type,
                sector=sector,
                market_cap=market_cap,
                recommendation=recommendation,
                risk_level=risk_level,
                expected_move=round(expected_move * 100, 2),
                confidence=round(confidence, 3)
            )

        except Exception as e:
            self.logger.debug(f"Error analyzing {symbol}: {e}")
            return None

    def get_stock_data(self, symbol: str, days: int = 60) -> Optional[pd.DataFrame]:
        """Get historical stock data"""
        # Check cache first
        cache_key = f"{symbol}_{days}"
        if cache_key in self.cache:
            cached_data, cached_time = self.cache[cache_key]
            if (datetime.now() - cached_time).seconds < self.cache_duration:
                return cached_data

        try:
            if self.polygon_client:
                # Use real Polygon data
                end_date = datetime.now()
                start_date = end_date - timedelta(days=days)

                aggs = self.polygon_client.get_aggs(
                    ticker=symbol,
                    multiplier=1,
                    timespan="day",
                    from_=start_date.strftime('%Y-%m-%d'),
                    to=end_date.strftime('%Y-%m-%d'),
                    limit=5000
                )

                if aggs:
                    data = pd.DataFrame([{
                        'timestamp': agg.timestamp,
                        'open': agg.open,
                        'high': agg.high,
                        'low': agg.low,
                        'close': agg.close,
                        'volume': agg.volume
                    } for agg in aggs])

                    data['timestamp'] = pd.to_datetime(data['timestamp'], unit='ms')
                    data.set_index('timestamp', inplace=True)

                    # Cache the data
                    self.cache[cache_key] = (data, datetime.now())

                    return data

            # Fallback to mock data if no API
            return self.generate_mock_data(symbol, days)

        except Exception as e:
            self.logger.debug(f"Data fetch error for {symbol}: {e}")
            return self.generate_mock_data(symbol, days)

    def generate_mock_data(self, symbol: str, days: int) -> pd.DataFrame:
        """Generate mock data for testing"""
        base_prices = {
            'SPY': 450, 'QQQ': 380, 'AAPL': 175, 'TSLA': 250,
            'NVDA': 500, 'MSFT': 420, 'AMD': 140, 'META': 350
        }

        base_price = base_prices.get(symbol, 100)
        dates = pd.date_range(end=datetime.now(), periods=days, freq='D')

        prices = []
        volume = []

        for i in range(days):
            # Random walk with trend
            if i == 0:
                price = base_price
            else:
                change = np.random.normal(0.001, 0.02)
                price = prices[-1] * (1 + change)

            prices.append(price)
            volume.append(np.random.randint(1000000, 10000000))

        data = pd.DataFrame({
            'open': [p * (1 + np.random.uniform(-0.01, 0.01)) for p in prices],
            'high': [p * (1 + abs(np.random.uniform(0, 0.02))) for p in prices],
            'low': [p * (1 - abs(np.random.uniform(0, 0.02))) for p in prices],
            'close': prices,
            'volume': volume
        }, index=dates)

        return data

    def calculate_rsi(self, prices: pd.Series, period: int = 14) -> float:
        """Calculate RSI"""
        delta = prices.diff()
        gain = (delta.where(delta > 0, 0)).rolling(period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
        rs = gain / (loss + 0.0001)
        rsi = 100 - (100 / (1 + rs))
        return rsi.iloc[-1] if not pd.isna(rsi.iloc[-1]) else 50

    def calculate_atr(self, data: pd.DataFrame, period: int = 14) -> float:
        """Calculate Average True Range"""
        high = data['high']
        low = data['low']
        close = data['close']

        tr1 = high - low
        tr2 = abs(high - close.shift())
        tr3 = abs(low - close.shift())

        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(period).mean()

        return atr.iloc[-1] if not pd.isna(atr.iloc[-1]) else 0

    def calculate_fear_greed(self, trend: str, vix: float, breadth: float) -> int:
        """Calculate simplified Fear & Greed index"""
        score = 50  # Neutral start

        # Trend component
        if trend == 'bullish':
            score += 20
        elif trend == 'bearish':
            score -= 20

        # VIX component
        if vix < 15:
            score += 15
        elif vix < 20:
            score += 5
        elif vix > 30:
            score -= 15
        elif vix > 25:
            score -= 5

        # Breadth component
        if breadth > 70:
            score += 15
        elif breadth > 60:
            score += 5
        elif breadth < 30:
            score -= 15
        elif breadth < 40:
            score -= 5

        return max(0, min(100, score))

    def analyze_sector_performance(self) -> Dict[str, List[str]]:
        """Analyze sector performance"""
        sector_scores = {}

        for sector, symbols in self.sectors.items():
            total_change = 0
            count = 0

            for symbol in symbols[:3]:  # Sample first 3
                try:
                    data = self.get_stock_data(symbol, days=5)
                    if data is not None and not data.empty and len(data) >= 2:
                        change = (data['close'].iloc[-1] - data['close'].iloc[0]) / data['close'].iloc[0]
                        total_change += change
                        count += 1
                except:
                    pass

            if count > 0:
                sector_scores[sector] = total_change / count

        # Sort sectors by performance
        sorted_sectors = sorted(sector_scores.items(), key=lambda x: x[1], reverse=True)

        return {
            'leaders': [s[0] for s in sorted_sectors[:2]],
            'laggards': [s[0] for s in sorted_sectors[-2:]]
        }

    def get_default_conditions(self) -> MarketConditions:
        """Get default market conditions"""
        return MarketConditions(
            timestamp=datetime.now(),
            market_trend='neutral',
            volatility_regime='normal',
            vix_level=20.0,
            spy_trend='sideways',
            volume_analysis='normal_volume',
            sector_leaders=['Technology'],
            sector_laggards=['Energy'],
            breadth=50.0,
            fear_greed_index=50,
            recommended_strategy='balanced',
            risk_adjustment=1.0
        )


class ConfigUpdater:
    """Updates config.py based on market conditions"""

    def __init__(self, config_path: str = "config.py"):
        self.config_path = config_path
        self.logger = logging.getLogger("ConfigUpdater")

    def update_config(self, opportunities: List[MarketOpportunity],
                      conditions: MarketConditions) -> Dict:
        """Update configuration based on scan results"""

        updates = {}

        # Select top symbols
        top_symbols = [opp.symbol for opp in opportunities[:20]
                       if opp.recommendation in ['BUY', 'SELL']]

        if top_symbols:
            updates['symbols'] = top_symbols

        # Adjust risk based on market conditions
        if conditions.volatility_regime == 'low':
            updates['max_positions'] = 15
            updates['default_position_pct'] = 0.10
            updates['default_stop_loss_pct'] = 0.003
            updates['default_take_profit_pct'] = 0.005
            updates['max_risk_per_trade'] = 0.015
        elif conditions.volatility_regime == 'high':
            updates['max_positions'] = 8
            updates['default_position_pct'] = 0.06
            updates['default_stop_loss_pct'] = 0.005
            updates['default_take_profit_pct'] = 0.008
            updates['max_risk_per_trade'] = 0.008
        elif conditions.volatility_regime == 'extreme':
            updates['max_positions'] = 5
            updates['default_position_pct'] = 0.04
            updates['default_stop_loss_pct'] = 0.007
            updates['default_take_profit_pct'] = 0.010
            updates['max_risk_per_trade'] = 0.005
        else:  # normal
            updates['max_positions'] = 10
            updates['default_position_pct'] = 0.08
            updates['default_stop_loss_pct'] = 0.004
            updates['default_take_profit_pct'] = 0.006
            updates['max_risk_per_trade'] = 0.01

        # Adjust strategy based on trend
        if conditions.market_trend == 'bullish':
            updates['min_rr_ratio'] = 1.2
            updates['rsi_oversold'] = 35
            updates['rsi_overbought'] = 75
            updates['signal_threshold'] = 0.08
        elif conditions.market_trend == 'bearish':
            updates['min_rr_ratio'] = 1.8
            updates['rsi_oversold'] = 25
            updates['rsi_overbought'] = 65
            updates['signal_threshold'] = 0.12
        else:  # neutral
            updates['min_rr_ratio'] = 1.5
            updates['rsi_oversold'] = 30
            updates['rsi_overbought'] = 70
            updates['signal_threshold'] = 0.10

        # Adjust trade frequency based on opportunities
        if len(opportunities) > 15:
            updates['min_trades_per_day'] = 50
            updates['target_trades_per_day'] = 100
        elif len(opportunities) > 8:
            updates['min_trades_per_day'] = 30
            updates['target_trades_per_day'] = 60
        else:
            updates['min_trades_per_day'] = 20
            updates['target_trades_per_day'] = 40

        # Apply risk adjustment
        updates['risk_adjustment'] = conditions.risk_adjustment

        self.logger.info(f"📝 Generated {len(updates)} configuration updates")

        return updates

    def write_config_file(self, updates: Dict) -> bool:
        """Write updates to config.py file"""
        try:
            # Read current config
            with open(self.config_path, 'r') as f:
                lines = f.readlines()

            # Update specific values
            for key, value in updates.items():
                for i, line in enumerate(lines):
                    if f"{key}:" in line or f"{key} =" in line:
                        if isinstance(value, str):
                            lines[i] = f"    {key} = '{value}'\n"
                        elif isinstance(value, list):
                            lines[i] = f"    {key} = {value}\n"
                        else:
                            lines[i] = f"    {key} = {value}\n"
                        break

            # Write back
            with open(self.config_path, 'w') as f:
                f.writelines(lines)

            self.logger.info(f"✅ Config file updated successfully")
            return True

        except Exception as e:
            self.logger.error(f"Failed to update config: {e}")
            return False


class MarketScannerGUI:
    """GUI for Market Scanner"""

    def __init__(self):
        self.root = ctk.CTk()
        self.root.title("VolanX™ Market Scanner | Auto-Configuration System")
        self.root.geometry("1200x700")

        self.scanner = MarketScanner()
        self.config_updater = ConfigUpdater()

        self.opportunities = []
        self.market_conditions = None
        self.scanning = False

        self.build_ui()

    def build_ui(self):
        """Build the user interface"""
        # Main container
        main_frame = ctk.CTkFrame(self.root)
        main_frame.pack(fill='both', expand=True, padx=10, pady=10)

        # Header
        self.build_header(main_frame)

        # Control Panel
        self.build_controls(main_frame)

        # Market Conditions Display
        self.build_conditions_display(main_frame)

        # Results Table
        self.build_results_table(main_frame)

        # Config Updates Panel
        self.build_config_panel(main_frame)

        # Status Bar
        self.build_status_bar(main_frame)

    def build_header(self, parent):
        """Build header section"""
        header = ctk.CTkFrame(parent, height=60)
        header.pack(fill='x', pady=(0, 10))

        title = ctk.CTkLabel(
            header,
            text="VolanX™ Market Scanner",
            font=ctk.CTkFont("Arial", 24, "bold"),
            text_color="#00aaff"
        )
        title.pack(side='left', padx=20, pady=10)

        subtitle = ctk.CTkLabel(
            header,
            text="Intelligent Market Analysis & Auto-Configuration",
            font=ctk.CTkFont("Arial", 12)
        )
        subtitle.pack(side='left', padx=10, pady=10)

        # Live time
        self.time_label = ctk.CTkLabel(
            header,
            text=datetime.now().strftime("%H:%M:%S"),
            font=ctk.CTkFont("Arial", 12, "bold")
        )
        self.time_label.pack(side='right', padx=20, pady=10)
        self.update_time()

    def build_controls(self, parent):
        """Build control panel"""
        control_frame = ctk.CTkFrame(parent, height=80)
        control_frame.pack(fill='x', pady=(0, 10))

        # Scan button
        self.scan_btn = ctk.CTkButton(
            control_frame,
            text="🔍 SCAN MARKET",
            command=self.start_scan,
            font=ctk.CTkFont("Arial", 14, "bold"),
            width=200,
            height=40,
            fg_color="#10b981"
        )
        self.scan_btn.pack(side='left', padx=20, pady=20)

        # Progress bar
        self.progress_var = ctk.DoubleVar()
        self.progress = ctk.CTkProgressBar(
            control_frame,
            variable=self.progress_var,
            width=400,
            height=20
        )
        self.progress.pack(side='left', padx=20, pady=20)

        # Progress label
        self.progress_label = ctk.CTkLabel(
            control_frame,
            text="Ready to scan",
            font=ctk.CTkFont("Arial", 10)
        )
        self.progress_label.pack(side='left', padx=10)

        # Auto-update checkbox
        self.auto_update_var = ctk.BooleanVar(value=True)
        self.auto_update_cb = ctk.CTkCheckBox(
            control_frame,
            text="Auto-Update Config",
            variable=self.auto_update_var,
            font=ctk.CTkFont("Arial", 12)
        )
        self.auto_update_cb.pack(side='right', padx=20)

    def build_conditions_display(self, parent):
        """Build market conditions display"""
        conditions_frame = ctk.CTkFrame(parent, height=100)
        conditions_frame.pack(fill='x', pady=(0, 10))

        ctk.CTkLabel(
            conditions_frame,
            text="MARKET CONDITIONS",
            font=ctk.CTkFont("Arial", 12, "bold")
        ).pack(pady=5)

        # Metrics row
        metrics_frame = ctk.CTkFrame(conditions_frame)
        metrics_frame.pack(fill='x', padx=20, pady=5)

        self.condition_labels = {}

        for i, (key, title) in enumerate([
            ('trend', 'Trend'),
            ('volatility', 'Volatility'),
            ('vix', 'VIX'),
            ('breadth', 'Breadth'),
            ('fear_greed', 'F&G'),
            ('strategy', 'Strategy')
        ]):
            frame = ctk.CTkFrame(metrics_frame)
            frame.pack(side='left', fill='both', expand=True, padx=5)

            ctk.CTkLabel(
                frame,
                text=title,
                font=ctk.CTkFont("Arial", 10)
            ).pack()

            label = ctk.CTkLabel(
                frame,
                text="--",
                font=ctk.CTkFont("Arial", 14, "bold")
            )
            label.pack()

            self.condition_labels[key] = label

    def build_results_table(self, parent):
        """Build results table"""
        table_frame = ctk.CTkFrame(parent)
        table_frame.pack(fill='both', expand=True, pady=(0, 10))

        ctk.CTkLabel(
            table_frame,
            text="TOP OPPORTUNITIES",
            font=ctk.CTkFont("Arial", 12, "bold")
        ).pack(pady=5)

        # Create treeview
        columns = ('Symbol', 'Price', 'Change%', 'Volume', 'RSI', 'Signal', 'Action', 'Risk', 'Confidence')

        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=15)

        # Configure columns
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=100)

        # Scrollbar
        scrollbar = ttk.Scrollbar(table_frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side='left', fill='both', expand=True, padx=(10, 0), pady=5)
        scrollbar.pack(side='right', fill='y', pady=5, padx=(0, 10))

        # Configure tags for coloring
        self.tree.tag_configure('buy', background='#065f46')
        self.tree.tag_configure('sell', background='#7f1d1d')
        self.tree.tag_configure('watch', background='#1e3a8a')

    def build_config_panel(self, parent):
        """Build configuration updates panel"""
        config_frame = ctk.CTkFrame(parent, height=120)
        config_frame.pack(fill='x', pady=(0, 10))

        ctk.CTkLabel(
            config_frame,
            text="CONFIGURATION UPDATES",
            font=ctk.CTkFont("Arial", 12, "bold")
        ).pack(pady=5)

        # Config text display
        self.config_text = ctk.CTkTextbox(config_frame, height=80, font=ctk.CTkFont("Consolas", 10))
        self.config_text.pack(fill='both', expand=True, padx=10, pady=5)

        # Apply button
        self.apply_btn = ctk.CTkButton(
            config_frame,
            text="📝 APPLY TO CONFIG.PY",
            command=self.apply_config,
            font=ctk.CTkFont("Arial", 12, "bold"),
            width=200,
            height=30,
            fg_color="#f59e0b"
        )
        self.apply_btn.pack(pady=5)

    def build_status_bar(self, parent):
        """Build status bar"""
        status_frame = ctk.CTkFrame(parent, height=30)
        status_frame.pack(fill='x')

        self.status_label = ctk.CTkLabel(
            status_frame,
            text="Ready",
            font=ctk.CTkFont("Arial", 10)
        )
        self.status_label.pack(side='left', padx=10, pady=5)

        self.opportunities_label = ctk.CTkLabel(
            status_frame,
            text="Opportunities: 0",
            font=ctk.CTkFont("Arial", 10, "bold")
        )
        self.opportunities_label.pack(side='right', padx=10, pady=5)

    def update_time(self):
        """Update time display"""
        self.time_label.configure(text=datetime.now().strftime("%H:%M:%S"))
        self.root.after(1000, self.update_time)

    def start_scan(self):
        """Start market scan in thread"""
        if self.scanning:
            return

        self.scanning = True
        self.scan_btn.configure(text="⏳ SCANNING...", state='disabled')
        self.status_label.configure(text="Scanning market...")

        # Clear previous results
        for item in self.tree.get_children():
            self.tree.delete(item)

        # Start scan in thread
        thread = threading.Thread(target=self.run_scan, daemon=True)
        thread.start()

    def run_scan(self):
        """Run the market scan"""
        try:
            # Scan market
            opportunities, conditions = self.scanner.scan_entire_market(
                progress_callback=self.update_progress
            )

            self.opportunities = opportunities
            self.market_conditions = conditions

            # Update UI in main thread
            self.root.after(0, self.display_results)

        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Scan Error", str(e)))
        finally:
            self.scanning = False
            self.root.after(0, lambda: self.scan_btn.configure(
                text="🔍 SCAN MARKET",
                state='normal'
            ))

    def update_progress(self, current: int, total: int, message: str):
        """Update progress bar"""
        progress = (current / total) * 100
        self.root.after(0, lambda: self.progress_var.set(progress))
        self.root.after(0, lambda: self.progress_label.configure(text=message))

    def display_results(self):
        """Display scan results"""
        # Update market conditions
        if self.market_conditions:
            cond = self.market_conditions
            self.condition_labels['trend'].configure(
                text=cond.market_trend.upper(),
                text_color=self.get_trend_color(cond.market_trend)
            )
            self.condition_labels['volatility'].configure(text=cond.volatility_regime.upper())
            self.condition_labels['vix'].configure(text=f"{cond.vix_level:.1f}")
            self.condition_labels['breadth'].configure(text=f"{cond.breadth:.0f}%")
            self.condition_labels['fear_greed'].configure(
                text=f"{cond.fear_greed_index}",
                text_color=self.get_fg_color(cond.fear_greed_index)
            )
            self.condition_labels['strategy'].configure(text=cond.recommended_strategy.replace('_', ' ').title())

        # Display opportunities
        for opp in self.opportunities[:20]:  # Show top 20
            tag = opp.recommendation.lower()

            values = (
                opp.symbol,
                f"${opp.price:.2f}",
                f"{opp.price_change_pct:+.2f}%",
                f"{opp.relative_volume:.1f}x",
                f"{opp.rsi:.1f}",
                opp.signal_type,
                opp.recommendation,
                opp.risk_level,
                f"{opp.confidence:.1%}"
            )

            self.tree.insert('', 'end', values=values, tags=(tag,))

        # Update status
        self.opportunities_label.configure(text=f"Opportunities: {len(self.opportunities)}")
        self.status_label.configure(text=f"Scan complete at {datetime.now().strftime('%H:%M:%S')}")

        # Generate config updates
        if self.auto_update_var.get():
            self.generate_config_updates()

    def generate_config_updates(self):
        """Generate configuration updates"""
        if not self.opportunities or not self.market_conditions:
            return

        updates = self.config_updater.update_config(
            self.opportunities,
            self.market_conditions
        )

        # Display updates
        config_text = "# Auto-generated configuration updates\n"
        config_text += f"# Generated at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        config_text += f"# Market: {self.market_conditions.market_trend}, "
        config_text += f"Volatility: {self.market_conditions.volatility_regime}\n\n"

        for key, value in updates.items():
            if isinstance(value, list):
                config_text += f"{key} = {value[:5]}...  # Top {len(value)} symbols\n"
            else:
                config_text += f"{key} = {value}\n"

        self.config_text.delete("1.0", "end")
        self.config_text.insert("1.0", config_text)

    def apply_config(self):
        """Apply configuration updates"""
        if not self.opportunities or not self.market_conditions:
            messagebox.showwarning("No Data", "Please run a scan first")
            return

        if messagebox.askyesno("Apply Configuration",
                               "This will update your config.py file. Continue?"):
            updates = self.config_updater.update_config(
                self.opportunities,
                self.market_conditions
            )

            if self.config_updater.write_config_file(updates):
                messagebox.showinfo("Success", "Configuration updated successfully!")
            else:
                messagebox.showerror("Error", "Failed to update configuration")

    def get_trend_color(self, trend: str) -> str:
        """Get color for trend"""
        if trend == 'bullish':
            return '#10b981'
        elif trend == 'bearish':
            return '#ef4444'
        else:
            return '#6b7280'

    def get_fg_color(self, value: int) -> str:
        """Get color for fear & greed"""
        if value >= 70:
            return '#10b981'
        elif value >= 30:
            return '#f59e0b'
        else:
            return '#ef4444'

    def run(self):
        """Run the GUI"""
        self.root.mainloop()


def main():
    """Main entry point"""
    print("\n" + "=" * 60)
    print("VolanX™ Market Scanner")
    print("Intelligent Market Analysis & Auto-Configuration")
    print("=" * 60)

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s | %(name)s | %(levelname)s | %(message)s',
        datefmt='%H:%M:%S'
    )

    # Check for API key
    if not os.getenv("POLYGON_API_KEY"):
        print("\n⚠️ WARNING: No POLYGON_API_KEY found in .env")
        print("The scanner will use simulated data.")
        print("Add your key to .env file for real market data.\n")

    # Launch GUI
    app = MarketScannerGUI()
    app.run()


if __name__ == "__main__":
    main()
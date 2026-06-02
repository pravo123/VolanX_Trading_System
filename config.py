#!/usr/bin/env python3

"""
VolanX™ Configuration Module - $14K MONTHLY TARGET VERSION
Developed by Wavervanir International LLC
=====================================================
Optimized for Quality Trading Approach:
- 140 trades/month (7 per day)
- 80% win rate target
- $50,000 position sizes
- 0.3% stop loss and take profit
"""

from dataclasses import dataclass, field
from typing import List, Dict, Tuple


@dataclass
class VolanXConfig:
    """VolanX Trading Configuration - $14K Monthly Target"""

    # ========================================
    # ACCOUNT SETTINGS - FIXED FOR $14K TARGET
    # ========================================
    account_size: float = 250_000.0  # $250K account
    daily_profit_target: float = 700.0  # $700 per day
    monthly_profit_target: float = 14_000.0  # $14K per month
    daily_drawdown_limit: float = 7_500.0  # 3% daily limit
    max_drawdown_pct: float = 0.10  # 10% max drawdown

    # ========================================
    # POSITION LIMITS - QUALITY FOCUSED
    # ========================================
    max_positions: int = 5  # Maximum 5 concurrent positions
    max_simultaneous_trades: int = 5  # Same as max_positions
    minimum_positions: int = 1
    optimal_positions: int = 3  # Ideal number of positions

    # ========================================
    # POSITION SIZING - $50K PER TRADE
    # ========================================
    default_position_pct: float = 0.20  # 20% = $50K on $250K
    max_position_size_pct: float = 0.25  # 25% max = $62.5K
    min_position_size_pct: float = 0.16  # 16% min = $40K
    target_capital_usage: float = 0.60  # Use max 60% = $150K at once

    # Fixed position values for consistency
    base_position_value: float = 50_000.0  # Standard position
    max_position_value: float = 62_500.0  # For best signals
    min_position_value: float = 40_000.0  # For minimum quality

    # ========================================
    # QUALITY TRADING SYMBOLS - HIGH LIQUIDITY
    # ========================================
    symbols: List[str] = field(default_factory=lambda: [
        # MEGA CAP TECH - Most liquid, best for consistent execution
        "AAPL",  # Apple - Most liquid stock
        "MSFT",  # Microsoft - Stable movements
        "NVDA",  # Nvidia - Good volatility
        "AMZN",  # Amazon - Large moves
        "META",  # Meta - Predictable patterns
        "GOOGL",  # Alphabet - Steady tech giant

        # HIGH VOLUME ETFs - Perfect for quality trades
        "SPY",  # S&P 500 - Ultimate liquidity
        "QQQ",  # Nasdaq - Tech sector moves

        # HIGH VOLATILITY FAVORITES - More opportunities
        "TSLA",  # Tesla - Best for volatility
        "AMD",  # AMD - Follows NVDA

        # ADDITIONAL QUALITY STOCKS
        "JPM",  # JP Morgan - Financial leader
        "BAC",  # Bank of America - Banking moves
        "XOM",  # Exxon - Energy sector
        "WMT",  # Walmart - Retail giant
        "UNH",  # UnitedHealth - Healthcare
    ])

    # ========================================
    # EXTENDED WATCHLIST - Additional opportunities
    # ========================================
    extended_watchlist: List[str] = field(default_factory=lambda: [
        # More tech stocks
        "AVGO", "CRM", "ADBE", "INTC", "ORCL",
        # Financials
        "GS", "MS", "WFC", "C", "AXP",
        # Consumer
        "HD", "NKE", "MCD", "SBUX", "TGT",
        # Healthcare
        "JNJ", "PFE", "ABBV", "MRK", "CVS"
    ])

    # ========================================
    # RISK/REWARD - 1:1 FOR 80% WIN RATE
    # ========================================
    default_stop_loss_pct: float = 0.003  # 0.3% stop loss
    default_take_profit_pct: float = 0.003  # 0.3% take profit
    min_rr_ratio: float = 0.8  # Minimum 0.8:1
    target_rr_ratio: float = 1.0  # Target 1:1 R:R
    max_rr_ratio: float = 1.5  # Maximum 1.5:1

    # ========================================
    # SIGNAL QUALITY REQUIREMENTS - 80% WIN RATE
    # ========================================
    min_win_probability: float = 0.78  # Minimum 78% win probability
    target_win_probability: float = 0.82  # Target 82% for buffer
    signal_threshold: float = 0.10  # 10% minimum signal strength
    min_confirmations: int = 4  # Require 4 confirmations
    ideal_confirmations: int = 6  # Ideal 6+ confirmations

    # ========================================
    # RSI SETTINGS - QUALITY LEVELS
    # ========================================
    rsi_oversold: int = 32  # Standard oversold
    rsi_overbought: int = 68  # Standard overbought
    rsi_extreme_oversold: int = 28  # Extreme oversold
    rsi_extreme_overbought: int = 72  # Extreme overbought
    rsi_period: int = 14

    # ========================================
    # BOLLINGER BAND SETTINGS
    # ========================================
    bb_period: int = 20
    bb_std_dev: float = 2.0
    bb_oversold_pct: float = 0.10  # Bottom 10%
    bb_overbought_pct: float = 0.90  # Top 10%
    bb_extreme_oversold_pct: float = 0.05  # Bottom 5%
    bb_extreme_overbought_pct: float = 0.95  # Top 5%

    # ========================================
    # VOLUME REQUIREMENTS
    # ========================================
    min_volume: float = 1_000_000  # Minimum 1M volume
    min_volume_spike: float = 1.8  # 1.8x average volume
    ideal_volume_spike: float = 2.5  # 2.5x for best signals
    max_spread_pct: float = 0.001  # Max 0.1% bid-ask spread

    # ========================================
    # TRADING TARGETS - 7 TRADES PER DAY
    # ========================================
    min_trades_per_day: int = 5  # Minimum 5 trades
    target_trades_per_day: int = 7  # Target 7 trades
    max_trades_per_day: int = 10  # Maximum 10 trades
    force_minimum_trades: bool = False  # Don't force bad trades
    force_trade_after_scans: int = 10  # Consider forcing after 10 empty scans

    # Monthly targets
    trades_per_month_target: int = 140  # 7 per day × 20 days
    profit_per_trade_target: float = 100.0  # $100 average

    # ========================================
    # API RATE LIMITS
    # ========================================
    api_requests_per_minute: int = 20  # Trader2B limit
    polygon_requests_per_minute: int = 5  # Polygon limit

    # ========================================
    # SCANNING & TIMING
    # ========================================
    update_interval: float = 5.0  # Scan every 5 seconds
    symbols_per_batch: int = 5  # Process 5 symbols at a time
    batch_delay: float = 1.0  # 1 second between batches
    clear_cache_on_scan: bool = False  # Keep cache for efficiency
    cache_duration: int = 3  # 3 second cache

    # ========================================
    # MARKET HOURS (Pacific Time)
    # ========================================
    market_open_hour: int = 6  # 6:30 AM PT (9:30 AM ET)
    market_open_minute: int = 30
    market_close_hour: int = 13  # 1:00 PM PT (4:00 PM ET)
    market_close_minute: int = 0
    bypass_market_check: bool = False  # Respect market hours

    # ========================================
    # OPTIMAL TRADING TIMES
    # ========================================
    # Best trading hours (in PT)
    morning_session_start: int = 6  # 6:30 AM PT
    morning_session_end: int = 8  # 8:30 AM PT (11:30 AM ET)

    afternoon_session_start: int = 11  # 11:00 AM PT (2:00 PM ET)
    afternoon_session_end: int = 13  # 1:00 PM PT (4:00 PM ET)

    # Avoid lunch hour
    avoid_lunch_start: int = 9  # 9:00 AM PT (12:00 PM ET)
    avoid_lunch_end: int = 10  # 10:00 AM PT (1:00 PM ET)
    avoid_lunch_hour: bool = True

    # Power hour trading
    power_hour_enabled: bool = True
    power_hour_start: int = 12  # 12:00 PM PT (3:00 PM ET)

    # ========================================
    # CAPITAL LIMITS - SAFETY MEASURES
    # ========================================
    absolute_max_capital: float = 250_000.0  # Hard limit
    safety_capital_limit: float = 150_000.0  # 60% safety limit
    circuit_breaker_level: float = 175_000.0  # 70% circuit breaker
    warning_level: float = 125_000.0  # 50% warning

    # ========================================
    # RISK MANAGEMENT
    # ========================================
    max_risk_per_trade: float = 0.003  # 0.3% max risk = $750 on $250K
    daily_loss_limit_pct: float = 0.03  # 3% daily loss limit
    consecutive_loss_limit: int = 3  # Stop after 3 consecutive losses

    # Recovery mode after losses
    recovery_mode_threshold: int = 2  # Enter recovery after 2 losses
    recovery_position_reduction: float = 0.5  # Reduce position by 50%

    # ========================================
    # POSITION MONITORING
    # ========================================
    use_scaled_exits: bool = False  # Take full profits at target
    use_trailing_stops: bool = True  # Use trailing stops
    trailing_stop_enabled: bool = True
    trailing_stop_activation: float = 0.002  # Activate at 0.2% profit
    trailing_stop_distance: float = 0.001  # Trail by 0.1%

    # ========================================
    # TIME-BASED EXITS
    # ========================================
    intraday_only_mode: bool = True  # Close all by EOD
    max_hold_time_minutes: int = 30  # 30 minutes max hold
    max_hold_time_scalp: int = 15  # 15 minutes for scalps
    max_hold_time_quality: int = 20  # 20 minutes for quality trades
    flat_exit_minutes: int = 10  # Exit if flat after 10 minutes

    # ========================================
    # PROFIT TARGETS
    # ========================================
    daily_profit_target_min: float = 500.0  # Minimum $500/day
    daily_profit_target_ideal: float = 700.0  # Ideal $700/day
    daily_profit_target_max: float = 1000.0  # Max $1000/day

    # Stop trading after reaching target
    stop_after_daily_target: bool = False  # Continue if doing well
    stop_after_daily_max: bool = True  # Stop at $1000 to protect

    # ========================================
    # ML MODEL SETTINGS
    # ========================================
    use_ml_models: bool = True  # Use ML if available
    ml_confidence_threshold: float = 0.65  # ML confidence threshold
    ml_weight_in_signal: float = 0.3  # 30% weight to ML signals
    retrain_interval_days: int = 7  # Retrain weekly

    # ========================================
    # PERFORMANCE TRACKING
    # ========================================
    track_pattern_success: bool = True
    pattern_memory_size: int = 500
    min_pattern_occurrences: int = 5
    pattern_confidence_threshold: float = 0.75

    # ========================================
    # TRADING MODES
    # ========================================
    quality_mode: bool = True  # Focus on quality over quantity
    aggressive_mode: bool = False  # Not aggressive
    scalping_enabled: bool = True  # Enable scalping
    momentum_enabled: bool = True  # Trade momentum
    reversal_enabled: bool = True  # Trade reversals
    breakout_enabled: bool = True  # Trade breakouts

    def __post_init__(self):
        """Validate and display configuration after initialization"""

        # Validate critical parameters
        assert self.max_positions <= 5, "Max positions should not exceed 5 for quality trading"
        assert self.default_stop_loss_pct == self.default_take_profit_pct, "Stop and take profit should be equal for 1:1 R:R"
        assert self.min_win_probability >= 0.75, "Minimum win probability should be at least 75%"

        # Calculate expected performance
        expected_daily_trades = self.target_trades_per_day
        expected_wins = expected_daily_trades * self.target_win_probability
        expected_losses = expected_daily_trades * (1 - self.target_win_probability)

        profit_per_win = self.base_position_value * self.default_take_profit_pct
        loss_per_loss = self.base_position_value * self.default_stop_loss_pct

        expected_daily_profit = (expected_wins * profit_per_win) - (expected_losses * loss_per_loss)
        expected_monthly_profit = expected_daily_profit * 20  # 20 trading days

        print("=" * 70)
        print("VolanX™ QUALITY TRADING CONFIGURATION")
        print("=" * 70)
        print(f"Account Size: ${self.account_size:,.0f}")
        print(f"Position Size: ${self.base_position_value:,.0f} ({self.default_position_pct * 100:.0f}% of capital)")
        print(f"Max Positions: {self.max_positions}")
        print(f"Symbols: {len(self.symbols)} primary stocks")
        print("-" * 70)
        print("RISK MANAGEMENT:")
        print(
            f"  Stop Loss: {self.default_stop_loss_pct * 100:.1f}% (${self.base_position_value * self.default_stop_loss_pct:.0f})")
        print(
            f"  Take Profit: {self.default_take_profit_pct * 100:.1f}% (${self.base_position_value * self.default_take_profit_pct:.0f})")
        print(f"  Risk/Reward: 1:{self.default_take_profit_pct / self.default_stop_loss_pct:.1f}")
        print(f"  Daily Loss Limit: ${self.daily_drawdown_limit:,.0f}")
        print("-" * 70)
        print("TARGETS:")
        print(f"  Daily Profit Target: ${self.daily_profit_target:.0f}")
        print(f"  Monthly Profit Target: ${self.monthly_profit_target:,.0f}")
        print(f"  Trades Per Day: {self.target_trades_per_day}")
        print(f"  Target Win Rate: {self.target_win_probability * 100:.0f}%")
        print("-" * 70)
        print("EXPECTED PERFORMANCE:")
        print(f"  Daily: {expected_daily_trades} trades")
        print(f"  Wins: {expected_wins:.1f} × ${profit_per_win:.0f} = ${expected_wins * profit_per_win:.0f}")
        print(f"  Losses: {expected_losses:.1f} × ${loss_per_loss:.0f} = ${expected_losses * loss_per_loss:.0f}")
        print(f"  Expected Daily P&L: ${expected_daily_profit:.0f}")
        print(f"  Expected Monthly P&L: ${expected_monthly_profit:,.0f}")
        print("-" * 70)
        print("TRADING SCHEDULE:")
        print(f"  Morning: {self.morning_session_start}:30 - {self.morning_session_end}:30 PT")
        print(f"  Avoid: {self.avoid_lunch_start}:00 - {self.avoid_lunch_end}:00 PT (Lunch)")
        print(f"  Afternoon: {self.afternoon_session_start}:00 - {self.afternoon_session_end}:00 PT")
        print(f"  Power Hour: {self.power_hour_start}:00 - {self.market_close_hour}:00 PT")
        print("=" * 70)

    def get_session_symbols(self) -> List[str]:
        """Get symbols based on trading session and volatility"""
        from datetime import datetime
        import pytz

        pacific = pytz.timezone('US/Pacific')
        now = datetime.now(pacific)
        current_hour = now.hour

        # Morning session - high volatility stocks
        if self.morning_session_start <= current_hour <= self.morning_session_end:
            return ["TSLA", "NVDA", "AMD", "META", "AAPL", "SPY", "QQQ"]

        # Avoid lunch hour
        elif self.avoid_lunch_hour and self.avoid_lunch_start <= current_hour < self.avoid_lunch_end:
            return ["SPY", "QQQ", "AAPL"]  # Only most liquid

        # Power hour - all liquid stocks
        elif self.power_hour_enabled and current_hour >= self.power_hour_start:
            return ["SPY", "QQQ", "NVDA", "AAPL", "TSLA", "AMZN", "MSFT"]

        # Regular session
        else:
            return self.symbols

    def adjust_for_market_conditions(self, volatility: str = "normal"):
        """Adjust parameters based on market conditions"""

        if volatility == "high":
            # Wider stops in high volatility
            self.default_stop_loss_pct = 0.004  # 0.4%
            self.default_take_profit_pct = 0.004  # 0.4%
            self.min_win_probability = 0.75  # Slightly lower threshold
            print("[CONFIG] Adjusted for HIGH volatility market")

        elif volatility == "low":
            # Tighter stops in low volatility
            self.default_stop_loss_pct = 0.0025  # 0.25%
            self.default_take_profit_pct = 0.0025  # 0.25%
            self.min_win_probability = 0.80  # Higher threshold
            print("[CONFIG] Adjusted for LOW volatility market")

        else:  # normal
            # Standard settings
            self.default_stop_loss_pct = 0.003  # 0.3%
            self.default_take_profit_pct = 0.003  # 0.3%
            self.min_win_probability = 0.78
            print("[CONFIG] Using NORMAL volatility settings")

    def get_summary(self) -> Dict:
        """Get configuration summary"""
        return {
            'account_size': self.account_size,
            'position_size': self.base_position_value,
            'max_positions': self.max_positions,
            'daily_target': self.daily_profit_target,
            'monthly_target': self.monthly_profit_target,
            'trades_per_day': self.target_trades_per_day,
            'stop_loss': f"{self.default_stop_loss_pct * 100:.1f}%",
            'take_profit': f"{self.default_take_profit_pct * 100:.1f}%",
            'win_rate_target': f"{self.target_win_probability * 100:.0f}%",
            'symbols_count': len(self.symbols),
            'risk_reward': '1:1'
        }

    def is_valid_for_trading(self) -> Tuple[bool, str]:
        """Check if configuration is valid for trading"""
        errors = []

        # Check critical values
        if self.account_size < 100_000:
            errors.append(f"Account size ${self.account_size:,.0f} too small for strategy")

        if self.max_positions > 5:
            errors.append(f"Max positions {self.max_positions} too high for quality trading")

        if self.default_stop_loss_pct != self.default_take_profit_pct:
            errors.append("Stop loss and take profit must be equal for 1:1 R:R")

        if self.min_win_probability < 0.75:
            errors.append(f"Min win probability {self.min_win_probability * 100:.0f}% too low")

        if not self.symbols:
            errors.append("No symbols configured")

        if errors:
            return False, "\n".join(errors)
        else:
            return True, "Configuration valid for $14K monthly target"


if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("VolanX Configuration Test - $14K Monthly Target")
    print("=" * 70)

    # Create configuration
    config = VolanXConfig()

    # Validate
    is_valid, message = config.is_valid_for_trading()
    if is_valid:
        print(f"\n✅ {message}")
    else:
        print(f"\n❌ Configuration ERRORS:\n{message}")

    # Show summary
    print("\nConfiguration Summary:")
    print("-" * 40)
    for key, value in config.get_summary().items():
        print(f"  {key:20} {value}")

    # Test session-based symbols
    print("\nCurrent Session Symbols:")
    session_symbols = config.get_session_symbols()
    print(f"  {', '.join(session_symbols)}")

    # Test market condition adjustment
    print("\nMarket Condition Adjustments:")
    config.adjust_for_market_conditions("high")
    config.adjust_for_market_conditions("normal")

    print("\n✅ Configuration ready for $14K monthly profit target!")
    print("=" * 70)
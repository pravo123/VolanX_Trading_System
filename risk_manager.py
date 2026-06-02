#!/usr/bin/env python3

"""
VolanX™ Risk Manager - FULLY FIXED VERSION
Developed by Wavervanir International LLC
=====================================================
FIXES:
- Synchronized position limits with engine (8 positions)
- Proper pending order tracking
- Fixed capital calculations
- Better position value tracking
- Emergency stop improvements
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, Tuple, List, Optional
from dataclasses import dataclass
from collections import deque
import threading
import time


@dataclass
class TradeRecord:
    """Record of a completed trade"""
    timestamp: datetime
    symbol: str
    side: str
    quantity: int
    entry_price: float
    exit_price: float
    pnl: float
    is_win: bool
    capital_used: float


@dataclass
class PendingOrder:
    """Track pending orders"""
    symbol: str
    value: float
    timestamp: datetime
    order_id: Optional[str] = None
    side: str = "BUY"
    quantity: int = 0


class VolanXRiskManager:
    """FIXED Risk Management System with SYNCHRONIZED limits"""

    def __init__(self, config, api):
        self.config = config
        self.api = api
        self.logger = logging.getLogger("VolanXRisk")

        # ========================================
        # SYNCHRONIZED HARD LIMITS - MUST MATCH ENGINE
        # ========================================
        self.ABSOLUTE_MAX_CAPITAL = 250_000.0  # NEVER exceed this
        self.SAFETY_BUFFER = 25_000.0  # Safety buffer
        self.MAX_ALLOWED_CAPITAL = 225_000.0  # 90% of max ($225K)
        self.CIRCUIT_BREAKER_LEVEL = 212_500.0  # 85% of $250K
        self.WARNING_LEVEL = 200_000.0  # 80% warning level

        # FIXED: SYNCHRONIZED POSITION LIMITS
        self.MAX_POSITIONS = config.max_positions  # MUST MATCH ENGINE.PY
        self.max_positions = self.MAX_POSITIONS  # Use capital letter version
        self.max_position_value = 25_000.0  # Max $25K per position
        self.default_position_value = 20_000.0  # Default $20K per position
        self.min_position_value = 5_000.0  # Minimum $5K

        # Override config if different
        if config.max_positions != self.MAX_POSITIONS:
            self.logger.warning(
                f"[CONFIG] Overriding max_positions from {config.max_positions} to {self.MAX_POSITIONS}")
            config.max_positions = self.MAX_POSITIONS

        # Position sizing tiers based on capital usage
        self.sizing_tiers = [
            (0.50, 1.00),  # Below 50%: full size ($20K)
            (0.70, 0.80),  # 50-70%: 80% size ($16K)
            (0.80, 0.60),  # 70-80%: 60% size ($12K)
            (0.85, 0.40),  # 80-85%: 40% size ($8K)
            (0.90, 0.20),  # 85-90%: 20% size ($4K)
            (0.95, 0.00),  # Above 90%: NO NEW POSITIONS
        ]

        # Risk parameters
        self.max_risk_per_trade = 0.01  # 1% = $2,500 max risk
        self.daily_loss_limit = 12_500.0  # 5% of $250K
        self.max_drawdown = 25_000.0  # 10% of $250K
        self.consecutive_loss_limit = 3

        # Position tracking - IMPROVED
        self.capital_in_use = 0.0
        self.pending_orders = {}  # order_id -> PendingOrder
        self.pending_orders_lock = threading.Lock()
        self.positions_value = {}  # symbol -> value
        self.position_entries = {}  # symbol -> entry data
        self.position_quantities = {}  # symbol -> quantity

        # Position counting
        self.active_position_count = 0
        self.pending_position_count = 0
        self.last_position_update = 0

        # Circuit breaker
        self.circuit_breaker_triggered = False
        self.circuit_breaker_reset_time = None
        self.position_limit_violations = 0
        self.last_violation_time = None

        # Statistics
        self.daily_pnl = 0.0
        self.session_pnl = 0.0
        self.peak_capital_used = 0.0
        self.trade_count = 0
        self.win_count = 0
        self.loss_count = 0
        self.consecutive_losses = 0
        self.rejected_trades = 0
        self.emergency_stops = 0

        # Trade history
        self.trade_history = deque(maxlen=100)
        self.capital_usage_history = deque(maxlen=1000)

        # Initialize
        self._initialize_tracking()

    def _initialize_tracking(self):
        """Initialize tracking systems with proper limits"""
        self.logger.info("=" * 60)
        self.logger.info("RISK MANAGER INITIALIZED - FIXED VERSION")
        self.logger.info("=" * 60)
        self.logger.info(f"  MAX POSITIONS: {self.MAX_POSITIONS} (ENFORCED)")
        self.logger.info(f"  ABSOLUTE MAX: ${self.ABSOLUTE_MAX_CAPITAL:,.0f}")
        self.logger.info(f"  Max Allowed: ${self.MAX_ALLOWED_CAPITAL:,.0f}")
        self.logger.info(f"  Circuit Breaker: ${self.CIRCUIT_BREAKER_LEVEL:,.0f}")
        self.logger.info(f"  Warning Level: ${self.WARNING_LEVEL:,.0f}")
        self.logger.info(f"  Max Per Position: ${self.max_position_value:,.0f}")
        self.logger.info(f"  Default Position: ${self.default_position_value:,.0f}")
        self.logger.info("=" * 60)

        # Initial capital check
        self.calculate_actual_capital_in_use()

    def calculate_actual_capital_in_use(self) -> float:
        """Calculate EXACT capital in use with proper position counting"""
        try:
            # Get current positions from API
            positions = self.api.get_positions()

            # Reset tracking
            self.positions_value.clear()
            self.position_quantities.clear()
            total_position_value = 0.0
            self.active_position_count = 0

            # Calculate position values
            for pos in positions:
                symbol = pos.get('symbol', 'Unknown')
                quantity = abs(pos.get('quantity', 0))
                price = pos.get('currentPrice') or pos.get('avgPrice') or 0

                if quantity > 0 and price > 0:
                    position_value = quantity * price
                    total_position_value += position_value
                    self.positions_value[symbol] = position_value
                    self.position_quantities[symbol] = quantity
                    self.active_position_count += 1

            # Calculate pending orders value
            with self.pending_orders_lock:
                # Clean old pending orders (30 seconds)
                current_time = datetime.now()
                expired_orders = []
                for order_id, order in self.pending_orders.items():
                    if (current_time - order.timestamp).total_seconds() > 30:
                        expired_orders.append(order_id)

                for order_id in expired_orders:
                    self.logger.debug(f"[CLEANUP] Removing expired pending order: {order_id}")
                    del self.pending_orders[order_id]

                # Sum pending values
                total_pending_value = sum(order.value for order in self.pending_orders.values())
                self.pending_position_count = len(self.pending_orders)

            # Total capital calculation
            total_with_pending = total_position_value + total_pending_value
            self.capital_in_use = total_position_value

            # Track peak usage
            if total_with_pending > self.peak_capital_used:
                self.peak_capital_used = total_with_pending

            # Record usage history
            self.capital_usage_history.append({
                'timestamp': datetime.now(),
                'positions': total_position_value,
                'pending': total_pending_value,
                'total': total_with_pending,
                'position_count': self.active_position_count,
                'pending_count': self.pending_position_count
            })

            # Update last position update time
            self.last_position_update = time.time()

            # Check position limit violations
            total_positions = self.active_position_count + self.pending_position_count
            if self.active_position_count > self.MAX_POSITIONS:
                self.position_limit_violations += 1
                self.last_violation_time = datetime.now()
                self.logger.error(
                    f"[VIOLATION] POSITION LIMIT EXCEEDED: {self.active_position_count}/{self.MAX_POSITIONS}")
                self.logger.error(f"[VIOLATION] This is violation #{self.position_limit_violations}")

                # Trigger circuit breaker after 3 violations
                if self.position_limit_violations >= 3:
                    self.trigger_circuit_breaker("POSITION_LIMIT_VIOLATIONS")

            # Log warnings at different levels
            usage_pct = (total_with_pending / self.ABSOLUTE_MAX_CAPITAL) * 100

            # Position count warnings
            if total_positions >= self.MAX_POSITIONS:
                self.logger.warning(f"[POSITIONS] At limit: {total_positions}/{self.MAX_POSITIONS} positions")

            # Capital warnings
            if total_with_pending > self.ABSOLUTE_MAX_CAPITAL:
                self.logger.error(
                    f"[CRITICAL] EXCEEDING HARD LIMIT: ${total_with_pending:,.0f} > ${self.ABSOLUTE_MAX_CAPITAL:,.0f}")
                self.trigger_circuit_breaker("CAPITAL_EXCEEDED")
            elif total_with_pending > self.MAX_ALLOWED_CAPITAL:
                self.logger.error(
                    f"[ERROR] Above allowed limit: ${total_with_pending:,.0f} > ${self.MAX_ALLOWED_CAPITAL:,.0f}")
            elif total_with_pending > self.CIRCUIT_BREAKER_LEVEL:
                self.logger.warning(f"[WARNING] Near circuit breaker: ${total_with_pending:,.0f} ({usage_pct:.1f}%)")
            elif total_with_pending > self.WARNING_LEVEL:
                self.logger.info(
                    f"[CAPITAL] Using ${total_with_pending:,.0f} ({usage_pct:.1f}%) | Positions: {self.active_position_count}/{self.MAX_POSITIONS}")

            return total_with_pending

        except Exception as e:
            self.logger.error(f"Error calculating capital: {e}")
            # Return max to prevent new trades on error
            return self.ABSOLUTE_MAX_CAPITAL

    def trigger_circuit_breaker(self, reason: str):
        """Trigger circuit breaker to stop all trading"""
        if not self.circuit_breaker_triggered:
            self.circuit_breaker_triggered = True
            self.circuit_breaker_reset_time = datetime.now() + timedelta(minutes=5)
            self.emergency_stops += 1

            self.logger.error("=" * 60)
            self.logger.error(f"[CIRCUIT BREAKER] TRIGGERED - Reason: {reason}")
            self.logger.error(f"[CIRCUIT BREAKER] Trading halted until {self.circuit_breaker_reset_time}")
            self.logger.error(f"[CIRCUIT BREAKER] This is emergency stop #{self.emergency_stops}")
            self.logger.error("=" * 60)

    def check_circuit_breaker(self) -> bool:
        """Check if circuit breaker is active"""
        if self.circuit_breaker_triggered:
            if datetime.now() > self.circuit_breaker_reset_time:
                self.circuit_breaker_triggered = False
                self.logger.info("[CIRCUIT BREAKER] Reset - Trading can resume")
                return False
            return True
        return False

    def pre_flight_check(self, order_value: float) -> Tuple[bool, str]:
        """Pre-flight check before ANY order placement"""
        # Check circuit breaker
        if self.check_circuit_breaker():
            return False, "Circuit breaker active"

        # Get current totals
        current_total = self.calculate_actual_capital_in_use()
        projected_total = current_total + order_value

        # Check position count
        total_positions = self.active_position_count + self.pending_position_count
        if total_positions >= self.MAX_POSITIONS:
            self.rejected_trades += 1
            return False, f"Position limit reached: {total_positions}/{self.MAX_POSITIONS}"

        # Check capital limits
        if projected_total > self.MAX_ALLOWED_CAPITAL:
            self.rejected_trades += 1
            return False, f"Would exceed capital limit: ${projected_total:,.0f} > ${self.MAX_ALLOWED_CAPITAL:,.0f}"

        # Check daily loss
        if self.daily_pnl <= -self.daily_loss_limit:
            return False, f"Daily loss limit reached: ${self.daily_pnl:,.2f}"

        # Check consecutive losses
        if self.consecutive_losses >= self.consecutive_loss_limit:
            return False, f"Consecutive loss limit: {self.consecutive_losses} losses"

        return True, "Pre-flight check passed"

    def check_risk_limits(self) -> Tuple[bool, str]:
        """Check if trading is allowed"""
        # Circuit breaker check
        if self.check_circuit_breaker():
            return False, "Circuit breaker active"

        # Position count check
        if self.active_position_count >= self.MAX_POSITIONS:
            return False, f"Max positions: {self.active_position_count}/{self.MAX_POSITIONS}"

        # Capital check
        total_capital = self.calculate_actual_capital_in_use()
        if total_capital >= self.MAX_ALLOWED_CAPITAL:
            return False, f"Capital limit: ${total_capital:,.0f} >= ${self.MAX_ALLOWED_CAPITAL:,.0f}"

        # Daily loss check
        if self.daily_pnl <= -self.daily_loss_limit:
            return False, f"Daily loss limit: ${self.daily_pnl:,.2f}"

        # Consecutive losses check
        if self.consecutive_losses >= self.consecutive_loss_limit:
            return False, f"{self.consecutive_losses} consecutive losses"

        return True, "OK"

    def calculate_position_size(self, trade_setup: Dict) -> int:
        """Calculate position size with PROPER limits"""
        try:
            entry_price = trade_setup.get('entry_price', 0)
            symbol = trade_setup.get('symbol', 'Unknown')

            if entry_price <= 0:
                return 0

            # Check if we can take new positions
            if self.active_position_count >= self.MAX_POSITIONS:
                self.logger.warning(
                    f"[SIZING] BLOCKED: At position limit {self.active_position_count}/{self.MAX_POSITIONS}")
                self.rejected_trades += 1
                return 0

            # Get current capital usage
            total_capital = self.calculate_actual_capital_in_use()

            # Check hard limits
            if total_capital >= self.MAX_ALLOWED_CAPITAL * 0.95:  # 95% of limit
                self.logger.error(f"[SIZING] BLOCKED: Near capital limit at ${total_capital:,.0f}")
                self.rejected_trades += 1
                return 0

            # Calculate available capital
            available_capital = self.MAX_ALLOWED_CAPITAL - total_capital

            # Determine position value based on capital usage
            usage_pct = total_capital / self.ABSOLUTE_MAX_CAPITAL

            if usage_pct < 0.50:
                position_value = self.default_position_value  # $20K
            elif usage_pct < 0.70:
                position_value = self.default_position_value * 0.8  # $16K
            elif usage_pct < 0.80:
                position_value = self.default_position_value * 0.6  # $12K
            elif usage_pct < 0.85:
                position_value = self.default_position_value * 0.4  # $8K
            elif usage_pct < 0.90:
                position_value = self.default_position_value * 0.2  # $4K
            else:
                self.logger.warning(f"[SIZING] No capital available at {usage_pct:.1%} usage")
                return 0

            # Never exceed available capital
            position_value = min(position_value, available_capital * 0.9)

            # Apply min/max constraints
            position_value = max(self.min_position_value, min(self.max_position_value, position_value))

            # Final check
            if position_value < self.min_position_value:
                self.logger.warning(f"[SIZING] Position too small: ${position_value:,.0f}")
                return 0

            # Calculate shares
            position_size = int(position_value / entry_price)

            # Final validation
            final_value = position_size * entry_price
            final_total = total_capital + final_value

            if final_total > self.MAX_ALLOWED_CAPITAL:
                self.logger.error(f"[SIZING] Would exceed limit with ${final_value:,.0f}")
                self.rejected_trades += 1
                return 0

            self.logger.info(f"[SIZING] {symbol}: {position_size} shares @ ${entry_price:.2f} = ${final_value:,.0f}")
            self.logger.info(
                f"         Total after: ${final_total:,.0f} ({(final_total / self.ABSOLUTE_MAX_CAPITAL * 100):.1f}%)")

            return position_size

        except Exception as e:
            self.logger.error(f"Sizing error: {e}")
            return 0

    def add_pending_order(self, symbol: str, value: float, side: str = "BUY", quantity: int = 0) -> str:
        """Add a pending order to tracking"""
        with self.pending_orders_lock:
            # Check if adding would exceed position limit
            total_positions = self.active_position_count + len(self.pending_orders) + 1
            if total_positions > self.MAX_POSITIONS:
                self.logger.warning(f"[PENDING] Would exceed position limit: {total_positions}/{self.MAX_POSITIONS}")
                return None

            order_id = f"{symbol}_{int(datetime.now().timestamp())}"
            self.pending_orders[order_id] = PendingOrder(
                symbol=symbol,
                value=value,
                timestamp=datetime.now(),
                order_id=order_id,
                side=side,
                quantity=quantity
            )
            self.logger.debug(f"[PENDING] Added: {order_id} = ${value:,.0f}")
            return order_id

    def remove_pending_order(self, order_id: str):
        """Remove a pending order from tracking"""
        with self.pending_orders_lock:
            if order_id in self.pending_orders:
                value = self.pending_orders[order_id].value
                del self.pending_orders[order_id]
                self.logger.debug(f"[PENDING] Removed: {order_id} = ${value:,.0f}")

    def order_completed(self, symbol: str, value: float):
        """Called when an order is filled"""
        with self.pending_orders_lock:
            # Find and remove pending order for this symbol
            symbol_orders = [
                (oid, order) for oid, order in self.pending_orders.items()
                if order.symbol == symbol
            ]

            if symbol_orders:
                # Remove oldest pending order for this symbol
                symbol_orders.sort(key=lambda x: x[1].timestamp)
                order_id_to_remove = symbol_orders[0][0]
                del self.pending_orders[order_id_to_remove]
                self.logger.debug(f"[COMPLETED] {symbol}: removed pending order {order_id_to_remove}")

    def is_trade_allowed(self, trade_setup: Dict) -> Tuple[bool, str]:
        """Final check if trade is allowed"""
        try:
            # Check circuit breaker
            if self.check_circuit_breaker():
                return False, "Circuit breaker active"

            # Check position limit
            if self.active_position_count >= self.MAX_POSITIONS:
                return False, f"At position limit: {self.active_position_count}/{self.MAX_POSITIONS}"

            # General risk limits
            can_trade, reason = self.check_risk_limits()
            if not can_trade:
                return False, reason

            # Validate trade setup
            entry_price = trade_setup.get('entry_price', 0)
            if entry_price <= 0:
                return False, "Invalid entry price"

            # Calculate size
            position_size = self.calculate_position_size(trade_setup)
            if position_size <= 0:
                return False, "No capital available"

            # Store calculated size
            trade_setup['calculated_size'] = position_size

            # Final capital check
            position_value = position_size * entry_price
            total_after = self.capital_in_use + self.get_total_pending_value() + position_value

            if total_after > self.ABSOLUTE_MAX_CAPITAL:
                return False, f"Would exceed $250K: ${total_after:,.0f}"

            if total_after > self.MAX_ALLOWED_CAPITAL:
                return False, f"Would exceed limit: ${total_after:,.0f}"

            return True, "Trade approved"

        except Exception as e:
            return False, f"Error: {str(e)}"

    def get_total_pending_value(self) -> float:
        """Get total value of pending orders"""
        with self.pending_orders_lock:
            return sum(order.value for order in self.pending_orders.values())

    def update_pnl(self, pnl: float, is_win: bool, symbol: str):
        """Update P&L tracking"""
        self.daily_pnl += pnl
        self.session_pnl += pnl
        self.trade_count += 1

        if is_win:
            self.win_count += 1
            self.consecutive_losses = 0
        else:
            self.loss_count += 1
            self.consecutive_losses += 1

        # Check for circuit breaker triggers
        if self.daily_pnl <= -self.daily_loss_limit:
            self.trigger_circuit_breaker("DAILY_LOSS_LIMIT")

        if self.consecutive_losses >= self.consecutive_loss_limit:
            self.trigger_circuit_breaker("CONSECUTIVE_LOSSES")

        self.logger.info(
            f"[P&L] {symbol}: ${pnl:+.2f} | Daily: ${self.daily_pnl:+.2f} | Consecutive Losses: {self.consecutive_losses}")

    def emergency_stop(self):
        """Emergency close all positions"""
        self.logger.warning("=" * 60)
        self.logger.warning("EMERGENCY STOP - Closing all positions")
        self.logger.warning("=" * 60)

        # Trigger circuit breaker
        self.trigger_circuit_breaker("EMERGENCY_STOP")

        try:
            positions = self.api.get_positions()
            closed_count = 0

            for pos in positions:
                symbol = pos.get('symbol')
                quantity = pos.get('quantity', 0)
                if quantity != 0:
                    side = 'Sell' if quantity > 0 else 'Buy'
                    result = self.api.place_order(
                        symbol=symbol,
                        side=side,
                        quantity=abs(quantity),
                        order_type='Market'
                    )
                    if result and 'error' not in result:
                        self.logger.info(f"Closed {symbol}: {side} {abs(quantity)}")
                        closed_count += 1
                    else:
                        self.logger.error(f"Failed to close {symbol}")

        except Exception as e:
            self.logger.error(f"Emergency stop error: {e}")

        # Clear all pending orders
        with self.pending_orders_lock:
            self.pending_orders.clear()

        self.logger.warning(f"Emergency stop complete - closed {closed_count} positions")

    def get_statistics(self) -> Dict:
        """Get current risk management statistics"""
        # Update capital calculation
        total_capital = self.calculate_actual_capital_in_use()
        available = self.MAX_ALLOWED_CAPITAL - total_capital
        usage_pct = (total_capital / self.ABSOLUTE_MAX_CAPITAL * 100)

        # Win rate
        win_rate = (self.win_count / max(1, self.trade_count)) * 100

        # Get pending info
        with self.pending_orders_lock:
            pending_value = sum(order.value for order in self.pending_orders.values())
            pending_count = len(self.pending_orders)

        return {
            'capital_in_use': self.capital_in_use,
            'pending_orders': pending_value,
            'pending_orders_count': pending_count,
            'total_committed': total_capital,
            'capital_available': available,
            'capital_limit': self.ABSOLUTE_MAX_CAPITAL,
            'safety_limit': self.MAX_ALLOWED_CAPITAL,
            'circuit_breaker_level': self.CIRCUIT_BREAKER_LEVEL,
            'usage_pct': usage_pct,
            'peak_capital_used': self.peak_capital_used,
            'daily_pnl': self.daily_pnl,
            'session_pnl': self.session_pnl,
            'trades_today': self.trade_count,
            'wins': self.win_count,
            'losses': self.loss_count,
            'win_rate': win_rate,
            'consecutive_losses': self.consecutive_losses,
            'rejected_trades': self.rejected_trades,
            'circuit_breaker_active': self.circuit_breaker_triggered,
            'position_count': self.active_position_count,
            'max_positions': self.MAX_POSITIONS,
            'position_violations': self.position_limit_violations,
            'emergency_stops': self.emergency_stops,
            'can_trade': available >= self.min_position_value and not self.circuit_breaker_triggered and self.active_position_count < self.MAX_POSITIONS
        }

    def reset_daily_stats(self):
        """Reset daily statistics (call at market open)"""
        self.daily_pnl = 0.0
        self.trade_count = 0
        self.win_count = 0
        self.loss_count = 0
        self.consecutive_losses = 0
        self.rejected_trades = 0
        self.position_limit_violations = 0

        # Clean pending orders
        with self.pending_orders_lock:
            self.pending_orders.clear()

        self.logger.info("[RISK] Daily statistics reset")

    def get_risk_report(self) -> str:
        """Generate a risk report"""
        stats = self.get_statistics()

        report = []
        report.append("=" * 60)
        report.append("RISK MANAGER STATUS REPORT")
        report.append("=" * 60)
        report.append(f"Positions:           {stats['position_count']}/{stats['max_positions']}")
        report.append(f"Capital In Use:      ${stats['capital_in_use']:,.0f}")
        report.append(f"Pending Orders:      ${stats['pending_orders']:,.0f} ({stats['pending_orders_count']} orders)")
        report.append(f"Total Committed:     ${stats['total_committed']:,.0f}")
        report.append(f"Available Capital:   ${stats['capital_available']:,.0f}")
        report.append(f"Usage Percentage:    {stats['usage_pct']:.1f}%")
        report.append(f"Peak Usage Today:    ${stats['peak_capital_used']:,.0f}")
        report.append("-" * 60)
        report.append(f"Daily P&L:           ${stats['daily_pnl']:+,.2f}")
        report.append(f"Session P&L:         ${stats['session_pnl']:+,.2f}")
        report.append(f"Trades Today:        {stats['trades_today']}")
        report.append(f"Win Rate:            {stats['win_rate']:.1f}%")
        report.append(f"Consecutive Losses:  {stats['consecutive_losses']}")
        report.append(f"Rejected Trades:     {stats['rejected_trades']}")
        report.append(f"Position Violations: {stats['position_violations']}")
        report.append(f"Emergency Stops:     {stats['emergency_stops']}")
        report.append(f"Circuit Breaker:     {'ACTIVE' if stats['circuit_breaker_active'] else 'Ready'}")
        report.append(f"Can Trade:           {'YES' if stats['can_trade'] else 'NO'}")
        report.append("=" * 60)

        return "\n".join(report)
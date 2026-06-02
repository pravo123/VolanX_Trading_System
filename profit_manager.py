#!/usr/bin/env python3

"""
VolanX™ Profit Manager Module - COMPLETE VERSION
Developed by Wavervanir International LLC
=====================================================
Advanced profit management with scaled exits, trailing profits, and R:R optimization
"""

import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from collections import defaultdict
import json


@dataclass
class ProfitTarget:
    """Represents a profit target level"""
    level: int  # 1, 2, 3, etc.
    percentage: float  # Target percentage (0.003 = 0.3%)
    exit_percentage: float  # How much to exit (0.5 = 50%)
    hit: bool = False
    hit_time: Optional[datetime] = None
    exit_order_id: Optional[str] = None


@dataclass
class TrailingProfit:
    """Trailing profit configuration"""
    activated: bool = False
    activation_level: float = 0.003  # Activate at 0.3%
    trail_distance: float = 0.001  # Trail by 0.1%
    highest_pnl: float = 0.0
    stop_level: float = 0.0
    last_update: Optional[datetime] = None


class ProfitTargetManager:
    """Advanced profit management system for optimal exits"""

    def __init__(self, api, config, logger=None):
        """
        Initialize profit manager

        Args:
            api: API instance for placing orders
            config: Configuration object
            logger: Logger instance
        """
        self.api = api
        self.config = config
        self.logger = logger or logging.getLogger("ProfitManager")

        # ========================================
        # PROFIT TARGET LEVELS
        # ========================================
        self.default_targets = [
            # (level, target%, exit%)
            (1, 0.002, 0.33),  # Level 1: Exit 33% at 0.2%
            (2, 0.003, 0.50),  # Level 2: Exit 50% of remaining at 0.3%
            (3, 0.005, 1.00),  # Level 3: Exit all at 0.5%
        ]

        # ========================================
        # TRACKING
        # ========================================
        self.position_targets = {}  # symbol -> List[ProfitTarget]
        self.partial_exits = {}  # symbol -> exit history
        self.trailing_profits = {}  # symbol -> TrailingProfit
        self.position_entries = {}  # symbol -> entry data
        self.exit_orders = {}  # order_id -> symbol

        # ========================================
        # STATISTICS
        # ========================================
        self.targets_hit = defaultdict(int)  # level -> count
        self.total_scaled_exits = 0
        self.total_trailing_exits = 0
        self.perfect_exits = 0  # Hit all targets
        self.premature_exits = 0  # Exited before target 1

        # ========================================
        # CONFIGURATION
        # ========================================
        self.use_scaled_exits = getattr(config, 'use_scaled_exits', True)
        self.use_trailing_profit = getattr(config, 'use_trailing_profit', True)
        self.aggressive_targets = getattr(config, 'aggressive_profit_taking', False)
        self.min_profit_for_partial = 0.001  # Minimum 0.1% before any partial exit

        self.logger.info("[PROFIT] Profit Manager initialized")
        self.logger.info(f"  Scaled Exits: {self.use_scaled_exits}")
        self.logger.info(f"  Trailing Profit: {self.use_trailing_profit}")

    def initialize_position(self, symbol: str, position: Dict, entry_price: float = None):
        """
        Initialize profit targets for a new position

        Args:
            symbol: Stock symbol
            position: Position data
            entry_price: Entry price (optional)
        """
        try:
            if entry_price is None:
                entry_price = position.get('avgPrice', 0)

            quantity = abs(position.get('quantity', 0))
            side = 'LONG' if position.get('quantity', 0) > 0 else 'SHORT'

            # Store entry data
            self.position_entries[symbol] = {
                'entry_price': entry_price,
                'entry_time': datetime.now(),
                'side': side,
                'original_quantity': quantity,
                'remaining_quantity': quantity
            }

            # Create profit targets
            targets = []
            for level, target_pct, exit_pct in self.default_targets:
                targets.append(ProfitTarget(
                    level=level,
                    percentage=target_pct,
                    exit_percentage=exit_pct
                ))

            # Adjust for aggressive mode
            if self.aggressive_targets:
                # Tighter, more frequent targets
                targets = [
                    ProfitTarget(1, 0.0015, 0.25),  # 0.15% - 25%
                    ProfitTarget(2, 0.0025, 0.33),  # 0.25% - 33%
                    ProfitTarget(3, 0.0035, 0.50),  # 0.35% - 50%
                    ProfitTarget(4, 0.0050, 1.00),  # 0.50% - 100%
                ]

            self.position_targets[symbol] = targets

            # Initialize trailing profit
            self.trailing_profits[symbol] = TrailingProfit()

            # Clear any old partial exits
            if symbol in self.partial_exits:
                del self.partial_exits[symbol]

            self.logger.info(f"[INIT] {symbol}: Initialized {len(targets)} profit targets")
            for target in targets:
                if side == 'LONG':
                    target_price = entry_price * (1 + target.percentage)
                else:
                    target_price = entry_price * (1 - target.percentage)
                self.logger.info(f"  Target {target.level}: "
                                 f"${target_price:.2f} (+{target.percentage * 100:.2f}%) "
                                 f"Exit {target.exit_percentage * 100:.0f}%")

        except Exception as e:
            self.logger.error(f"Error initializing position {symbol}: {e}")

    async def check_profit_targets(self, symbol: str, position: Dict, pnl_pct: float):
        """
        Check and execute profit targets

        Args:
            symbol: Stock symbol
            position: Current position data
            pnl_pct: Current P&L percentage
        """
        try:
            # Skip if no targets configured
            if symbol not in self.position_targets:
                return

            # Skip if position is closed
            quantity = position.get('quantity', 0)
            if quantity == 0:
                await self.cleanup_position(symbol)
                return

            targets = self.position_targets[symbol]
            entry_data = self.position_entries.get(symbol, {})

            # Check scaled exits
            if self.use_scaled_exits:
                await self._check_scaled_targets(symbol, position, pnl_pct, targets)

            # Check trailing profit
            if self.use_trailing_profit:
                await self._check_trailing_profit(symbol, position, pnl_pct)

            # Check if all targets hit (perfect exit)
            if all(t.hit for t in targets):
                self.perfect_exits += 1
                self.logger.info(f"🎯 {symbol}: PERFECT EXIT - All targets hit!")

        except Exception as e:
            self.logger.error(f"Error checking targets for {symbol}: {e}")

    async def _check_scaled_targets(self, symbol: str, position: Dict,
                                    pnl_pct: float, targets: List[ProfitTarget]):
        """Check and execute scaled profit targets"""

        current_quantity = abs(position.get('quantity', 0))
        side = 'LONG' if position.get('quantity', 0) > 0 else 'SHORT'
        current_price = position.get('currentPrice', 0)

        for target in targets:
            # Skip if already hit
            if target.hit:
                continue

            # Check if target reached
            target_reached = pnl_pct >= target.percentage * 100

            if target_reached:
                # Mark as hit
                target.hit = True
                target.hit_time = datetime.now()
                self.targets_hit[target.level] += 1

                # Calculate exit quantity
                if target.exit_percentage >= 1.0:
                    # Exit all remaining
                    exit_quantity = current_quantity
                else:
                    # Exit partial
                    if target.level == 1:
                        # First target - percentage of original
                        original_qty = self.position_entries[symbol]['original_quantity']
                        exit_quantity = int(original_qty * target.exit_percentage)
                    else:
                        # Subsequent targets - percentage of remaining
                        exit_quantity = int(current_quantity * target.exit_percentage)

                # Ensure minimum quantity
                exit_quantity = max(1, exit_quantity)

                # Don't exit more than we have
                exit_quantity = min(exit_quantity, current_quantity)

                if exit_quantity > 0:
                    self.logger.info(f"📈 {symbol}: TARGET {target.level} HIT at {pnl_pct:.2f}%")
                    self.logger.info(f"   Exiting {exit_quantity}/{current_quantity} shares")

                    # Place exit order
                    exit_side = 'Sell' if side == 'LONG' else 'Buy'

                    result = await asyncio.to_thread(
                        self.api.place_order,
                        symbol=symbol,
                        side=exit_side,
                        quantity=exit_quantity,
                        order_type='Market'
                    )

                    if result and 'error' not in result:
                        order_id = result.get('orderId', 'Unknown')
                        target.exit_order_id = order_id
                        self.exit_orders[order_id] = symbol
                        self.total_scaled_exits += 1

                        # Track partial exit
                        if symbol not in self.partial_exits:
                            self.partial_exits[symbol] = []

                        self.partial_exits[symbol].append({
                            'level': target.level,
                            'quantity': exit_quantity,
                            'price': current_price,
                            'pnl_pct': pnl_pct,
                            'time': datetime.now(),
                            'order_id': order_id
                        })

                        # Update remaining quantity
                        self.position_entries[symbol]['remaining_quantity'] -= exit_quantity

                        self.logger.info(f"✅ Partial exit order placed: {order_id}")
                    else:
                        self.logger.error(f"Failed to place partial exit for {symbol}")
                        target.hit = False  # Reset if order failed

    async def _check_trailing_profit(self, symbol: str, position: Dict, pnl_pct: float):
        """Check and manage trailing profit stops"""

        if symbol not in self.trailing_profits:
            return

        trailing = self.trailing_profits[symbol]
        current_price = position.get('currentPrice', 0)
        quantity = position.get('quantity', 0)
        side = 'LONG' if quantity > 0 else 'SHORT'

        # Convert percentage to decimal
        pnl_decimal = pnl_pct / 100

        # Check activation
        if not trailing.activated and pnl_decimal >= trailing.activation_level:
            trailing.activated = True
            trailing.highest_pnl = pnl_decimal
            trailing.stop_level = pnl_decimal - trailing.trail_distance
            trailing.last_update = datetime.now()

            self.logger.info(f"🔄 {symbol}: TRAILING PROFIT ACTIVATED at {pnl_pct:.2f}%")
            self.logger.info(f"   Stop at {trailing.stop_level * 100:.2f}%")

        # Update trailing stop if active
        elif trailing.activated:
            # Update highest P&L
            if pnl_decimal > trailing.highest_pnl:
                trailing.highest_pnl = pnl_decimal
                new_stop = pnl_decimal - trailing.trail_distance

                # Only move stop up (for longs) or down (for shorts)
                if new_stop > trailing.stop_level:
                    trailing.stop_level = new_stop
                    trailing.last_update = datetime.now()

                    self.logger.debug(f"[TRAIL] {symbol}: Updated stop to {trailing.stop_level * 100:.2f}%")

            # Check if stop hit
            if pnl_decimal <= trailing.stop_level:
                self.logger.warning(f"🛑 {symbol}: TRAILING STOP HIT at {pnl_pct:.2f}%")
                self.logger.info(f"   Peak: {trailing.highest_pnl * 100:.2f}%, Stop: {trailing.stop_level * 100:.2f}%")

                # Exit entire position
                exit_side = 'Sell' if side == 'LONG' else 'Buy'
                exit_quantity = abs(quantity)

                result = await asyncio.to_thread(
                    self.api.place_order,
                    symbol=symbol,
                    side=exit_side,
                    quantity=exit_quantity,
                    order_type='Market'
                )

                if result and 'error' not in result:
                    self.total_trailing_exits += 1
                    self.logger.info(f"✅ Trailing stop exit executed: {result.get('orderId')}")

                    # Track the exit
                    if symbol not in self.partial_exits:
                        self.partial_exits[symbol] = []

                    self.partial_exits[symbol].append({
                        'type': 'trailing_stop',
                        'quantity': exit_quantity,
                        'price': current_price,
                        'pnl_pct': pnl_pct,
                        'peak_pnl': trailing.highest_pnl * 100,
                        'time': datetime.now()
                    })

    async def execute_partial_exit(self, symbol: str, exit_percentage: float,
                                   reason: str = "manual") -> bool:
        """
        Execute a partial exit

        Args:
            symbol: Stock symbol
            exit_percentage: Percentage to exit (0.5 = 50%)
            reason: Reason for exit

        Returns:
            bool: Success status
        """
        try:
            # Get current position
            positions = self.api.get_positions()
            position = next((p for p in positions if p.get('symbol') == symbol), None)

            if not position:
                self.logger.warning(f"No position found for {symbol}")
                return False

            quantity = abs(position.get('quantity', 0))
            side = 'LONG' if position.get('quantity', 0) > 0 else 'SHORT'

            # Calculate exit quantity
            exit_quantity = max(1, int(quantity * exit_percentage))

            # Place exit order
            exit_side = 'Sell' if side == 'LONG' else 'Buy'

            self.logger.info(f"[PARTIAL] {symbol}: Exiting {exit_quantity}/{quantity} ({exit_percentage * 100:.0f}%)")

            result = await asyncio.to_thread(
                self.api.place_order,
                symbol=symbol,
                side=exit_side,
                quantity=exit_quantity,
                order_type='Market'
            )

            if result and 'error' not in result:
                # Track the exit
                if symbol not in self.partial_exits:
                    self.partial_exits[symbol] = []

                self.partial_exits[symbol].append({
                    'type': 'partial',
                    'reason': reason,
                    'quantity': exit_quantity,
                    'percentage': exit_percentage,
                    'time': datetime.now(),
                    'order_id': result.get('orderId')
                })

                return True

            return False

        except Exception as e:
            self.logger.error(f"Error executing partial exit for {symbol}: {e}")
            return False

    def get_position_targets_status(self, symbol: str) -> Dict:
        """
        Get current status of profit targets for a position

        Args:
            symbol: Stock symbol

        Returns:
            Dict: Target status information
        """
        if symbol not in self.position_targets:
            return {'error': 'No targets configured'}

        targets = self.position_targets[symbol]
        entry_data = self.position_entries.get(symbol, {})
        trailing = self.trailing_profits.get(symbol)

        status = {
            'symbol': symbol,
            'entry_price': entry_data.get('entry_price', 0),
            'original_quantity': entry_data.get('original_quantity', 0),
            'remaining_quantity': entry_data.get('remaining_quantity', 0),
            'targets': []
        }

        for target in targets:
            status['targets'].append({
                'level': target.level,
                'percentage': target.percentage * 100,
                'exit_percentage': target.exit_percentage * 100,
                'hit': target.hit,
                'hit_time': target.hit_time.isoformat() if target.hit_time else None
            })

        if trailing and trailing.activated:
            status['trailing'] = {
                'activated': True,
                'highest_pnl': trailing.highest_pnl * 100,
                'stop_level': trailing.stop_level * 100,
                'last_update': trailing.last_update.isoformat() if trailing.last_update else None
            }

        if symbol in self.partial_exits:
            status['exits'] = len(self.partial_exits[symbol])
            status['last_exit'] = self.partial_exits[symbol][-1]['time'].isoformat()

        return status

    def adjust_targets_for_market_conditions(self, volatility: str = "normal"):
        """
        Adjust profit targets based on market conditions

        Args:
            volatility: Market volatility level ('low', 'normal', 'high')
        """
        if volatility == "high":
            # Wider targets in high volatility
            self.default_targets = [
                (1, 0.003, 0.33),  # 0.3%
                (2, 0.005, 0.50),  # 0.5%
                (3, 0.008, 1.00),  # 0.8%
            ]
            self.trailing_profits = TrailingProfit(
                activation_level=0.004,
                trail_distance=0.002
            )
            self.logger.info("[ADJUST] Targets adjusted for HIGH volatility")

        elif volatility == "low":
            # Tighter targets in low volatility
            self.default_targets = [
                (1, 0.0015, 0.33),  # 0.15%
                (2, 0.0025, 0.50),  # 0.25%
                (3, 0.0040, 1.00),  # 0.40%
            ]
            self.trailing_profits = TrailingProfit(
                activation_level=0.002,
                trail_distance=0.0008
            )
            self.logger.info("[ADJUST] Targets adjusted for LOW volatility")

        else:  # normal
            self.default_targets = [
                (1, 0.002, 0.33),
                (2, 0.003, 0.50),
                (3, 0.005, 1.00),
            ]
            self.logger.info("[ADJUST] Using normal volatility targets")

    async def emergency_exit_all(self):
        """Emergency exit all positions with partial exits"""
        self.logger.warning("[EMERGENCY] Exiting all positions with partial exits")

        positions = self.api.get_positions()

        for position in positions:
            symbol = position.get('symbol')
            quantity = position.get('quantity', 0)

            if quantity != 0:
                side = 'Sell' if quantity > 0 else 'Buy'

                try:
                    result = await asyncio.to_thread(
                        self.api.place_order,
                        symbol=symbol,
                        side=side,
                        quantity=abs(quantity),
                        order_type='Market'
                    )

                    if result and 'error' not in result:
                        self.logger.info(f"✅ Emergency exit for {symbol}: {result.get('orderId')}")
                    else:
                        self.logger.error(f"Failed emergency exit for {symbol}")

                except Exception as e:
                    self.logger.error(f"Emergency exit error for {symbol}: {e}")

    async def cleanup_position(self, symbol: str):
        """Clean up data for closed position"""

        # Remove from tracking
        if symbol in self.position_targets:
            del self.position_targets[symbol]
        if symbol in self.trailing_profits:
            del self.trailing_profits[symbol]
        if symbol in self.position_entries:
            del self.position_entries[symbol]

        # Keep partial exits for history

        self.logger.debug(f"[CLEANUP] Cleaned up data for {symbol}")

    def get_statistics(self) -> Dict:
        """Get profit manager statistics"""

        total_targets_configured = sum(
            len(targets) for targets in self.position_targets.values()
        )

        total_targets_hit = sum(self.targets_hit.values())

        active_trailing = sum(
            1 for t in self.trailing_profits.values() if t.activated
        )

        return {
            'active_positions': len(self.position_targets),
            'total_targets_configured': total_targets_configured,
            'total_targets_hit': total_targets_hit,
            'targets_by_level': dict(self.targets_hit),
            'total_scaled_exits': self.total_scaled_exits,
            'total_trailing_exits': self.total_trailing_exits,
            'perfect_exits': self.perfect_exits,
            'premature_exits': self.premature_exits,
            'active_trailing_stops': active_trailing,
            'partial_exits_count': sum(len(exits) for exits in self.partial_exits.values())
        }

    def export_exit_history(self, filepath: str = "exit_history.json"):
        """Export exit history to file"""

        history = {
            'exported_at': datetime.now().isoformat(),
            'statistics': self.get_statistics(),
            'partial_exits': {}
        }

        # Convert datetime objects for JSON serialization
        for symbol, exits in self.partial_exits.items():
            history['partial_exits'][symbol] = []
            for exit in exits:
                exit_data = exit.copy()
                if 'time' in exit_data:
                    exit_data['time'] = exit_data['time'].isoformat()
                history['partial_exits'][symbol].append(exit_data)

        try:
            with open(filepath, 'w') as f:
                json.dump(history, f, indent=2)
            self.logger.info(f"Exit history exported to {filepath}")
        except Exception as e:
            self.logger.error(f"Failed to export history: {e}")


# Example usage and testing
if __name__ == "__main__":
    import asyncio


    # Mock API for testing
    class MockAPI:
        def place_order(self, **kwargs):
            return {'orderId': f"TEST_{kwargs['symbol']}_{kwargs['side']}"}

        def get_positions(self):
            return [
                {'symbol': 'AAPL', 'quantity': 100, 'avgPrice': 150.00, 'currentPrice': 151.50}
            ]


    # Mock config
    class MockConfig:
        use_scaled_exits = True
        use_trailing_profit = True
        aggressive_profit_taking = False


    # Setup
    api = MockAPI()
    config = MockConfig()
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('%(asctime)s - %(message)s'))
    logger.addHandler(handler)

    # Create manager
    profit_mgr = ProfitTargetManager(api, config, logger)

    # Test initialization
    position = {'quantity': 100, 'avgPrice': 150.00}
    profit_mgr.initialize_position('AAPL', position)


    # Test profit checking
    async def test():
        # Simulate different P&L levels
        for pnl in [0.1, 0.2, 0.3, 0.5, 0.8]:
            print(f"\nTesting P&L: {pnl}%")
            position = {'quantity': 100, 'avgPrice': 150.00, 'currentPrice': 150 * (1 + pnl / 100)}
            await profit_mgr.check_profit_targets('AAPL', position, pnl)

        # Get statistics
        stats = profit_mgr.get_statistics()
        print("\nStatistics:", stats)

        # Get target status
        status = profit_mgr.get_position_targets_status('AAPL')
        print("\nTarget Status:", status)


    # Run test
    asyncio.run(test())

    print("\n✅ Profit Manager Test Complete")
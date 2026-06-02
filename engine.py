#!/usr/bin/env python3

"""
VolanX™ Complete Trading Engine - ENHANCED 90% WIN RATE VERSION
Developed by Wavervanir International LLC
=====================================================
MODIFICATIONS:
- Integrated enhanced strategy for 90% win rate
- Adjusted for lower frequency, higher quality trades
- Added ML confidence tracking
- Optimized for ultra-conservative trading
"""

import os
import asyncio
import logging
import threading
from datetime import datetime, time, timedelta
from collections import deque
from typing import Dict, List, Tuple, Optional
import pytz


class SmartRateLimiter:
    """Intelligent rate limiter for API calls"""

    def __init__(self, max_requests_per_minute: int = 5, name: str = "API"):
        self.max_requests_per_minute = max_requests_per_minute
        self.name = name
        self.request_times = deque()
        self.min_interval = 60.0 / max_requests_per_minute
        self.last_request_time = 0
        self.lock = threading.Lock()

    async def wait_if_needed(self):
        """Wait if necessary to respect rate limits"""
        with self.lock:
            current_time = datetime.now().timestamp()

            # Remove old requests
            while self.request_times and current_time - self.request_times[0] > 60:
                self.request_times.popleft()

            # Check if at limit
            if len(self.request_times) >= self.max_requests_per_minute:
                oldest = self.request_times[0]
                wait_time = 60 - (current_time - oldest) + 0.1
                if wait_time > 0:
                    await asyncio.sleep(wait_time)
                    current_time = datetime.now().timestamp()

            # Ensure minimum interval
            since_last = current_time - self.last_request_time
            if since_last < self.min_interval:
                await asyncio.sleep(self.min_interval - since_last)
                current_time = datetime.now().timestamp()

            # Record request
            self.request_times.append(current_time)
            self.last_request_time = current_time


class OrderQueue:
    def __init__(self, max_orders_per_minute=20):
        self.queue = None
        self.max_orders_per_minute = max_orders_per_minute
        self.order_timestamps = []
        self.processing = False
        self.processing_task = None
        self.total_pending_value = 0.0
        self.pending_lock = threading.Lock()
        self.pending_orders = {}  # order_id -> order_data

    def create_queue(self):
        """Create queue in current event loop"""
        self.queue = asyncio.Queue()

    async def add_order(self, order_data):
        """Add order with synchronized value tracking"""
        if self.queue is None:
            self.create_queue()

        # Thread-safe value tracking
        with self.pending_lock:
            # Check if adding this would exceed limit
            new_total = self.total_pending_value + order_data.get('position_value', 0)
            if new_total > 225_000:  # Safety check
                raise ValueError(f"Order would exceed limit: ${new_total:,.0f}")

            self.total_pending_value = new_total

            # Track pending order
            order_id = f"{order_data['symbol']}_{datetime.now().timestamp()}"
            self.pending_orders[order_id] = order_data

        await self.queue.put(order_data)
        return order_id

    async def process_orders(self, api, logger, risk_manager=None, engine=None):
        """Process orders with rate limiting and capital tracking"""
        if self.queue is None:
            self.create_queue()

        self.processing = True
        logger.info("[ORDERS] Order processor started")

        while self.processing:
            try:
                # Get order with timeout
                order_data = await asyncio.wait_for(self.queue.get(), timeout=30.0)

                # Rate limiting
                current_time = datetime.now().timestamp()
                self.order_timestamps = [t for t in self.order_timestamps if current_time - t < 60]

                if len(self.order_timestamps) >= self.max_orders_per_minute:
                    wait_time = 60 - (current_time - self.order_timestamps[0])
                    if wait_time > 0:
                        logger.info(f"[RATE] Waiting {wait_time:.1f}s")
                        await asyncio.sleep(wait_time)

                # Log order attempt - ENHANCED for 90% win rate
                logger.info(
                    f"[ORDER] {order_data['side']} {order_data['quantity']} {order_data['symbol']} @ ${order_data.get('entry_price', 0):.2f}")
                if 'win_probability' in order_data:
                    logger.info(f"        Win Probability: {order_data['win_probability']:.1%}")
                if 'ml_confidence' in order_data:
                    logger.info(f"        ML Confidence: {order_data['ml_confidence']:.1%}")

                # Place the order
                result = await asyncio.to_thread(
                    api.place_order,
                    symbol=order_data['symbol'],
                    side=order_data['side'],
                    quantity=order_data['quantity'],
                    order_type=order_data.get('order_type', 'Market'),
                    price=order_data.get('entry_price'),
                    tp_offset=order_data.get('tp_offset'),
                    sl_offset=order_data.get('sl_offset')
                )

                self.order_timestamps.append(current_time)

                # Update tracking
                with self.pending_lock:
                    # Remove from pending value
                    if 'position_value' in order_data:
                        self.total_pending_value -= order_data['position_value']

                    # Update engine tracking if available
                    if engine and hasattr(engine, 'pending_symbols'):
                        symbol = order_data['symbol']
                        if result and 'error' not in result:
                            # Order succeeded - will become active position
                            # Track success for ML learning
                            if hasattr(engine, 'track_order_success'):
                                engine.track_order_success(order_data)
                        else:
                            # Order failed - remove from pending
                            if symbol in engine.pending_symbols:
                                engine.pending_symbols.discard(symbol)

                    # Notify risk manager
                    if risk_manager:
                        risk_manager.order_completed(
                            order_data['symbol'],
                            order_data.get('position_value', 0)
                        )

                if result and 'error' not in result:
                    logger.info(f"[SUCCESS] Order placed: {result.get('orderId', 'Unknown')}")
                else:
                    error_msg = result.get('error', 'Unknown') if result else 'No response'
                    logger.warning(f"[FAILED] {error_msg}")

                self.queue.task_done()
                await asyncio.sleep(2.0)  # Minimum delay between orders

            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                logger.info("[ORDERS] Order processor cancelled")
                break
            except Exception as e:
                logger.error(f"[ORDER] Error: {e}")
                await asyncio.sleep(5)

    def stop(self):
        """Stop order processing"""
        self.processing = False
        if self.processing_task:
            self.processing_task.cancel()
        self.queue = None
        self.total_pending_value = 0.0
        self.pending_orders.clear()


class VolanXTradingEngine:
    """Enhanced trading engine optimized for 90% win rate"""

    def __init__(self, config, logger):
        self.config = config
        self.logger = logger

        # SYNCHRONIZED CONFIGURATION VALUES
        self.MAX_POSITIONS = 8  # HARD LIMIT
        self.POSITION_SIZE_PCT = 0.08  # 8% of capital
        self.ABSOLUTE_MAX_CAPITAL = 250_000.0
        self.SAFETY_LIMIT = 225_000.0  # 90% of max
        self.EMERGENCY_STOP_LEVEL = 240_000.0  # 96% trigger

        # Override config if different
        if config.max_positions != self.MAX_POSITIONS:
            self.logger.warning(
                f"[CONFIG] Overriding max_positions from {config.max_positions} to {self.MAX_POSITIONS}")
            config.max_positions = self.MAX_POSITIONS

        # Initialize components
        from api import WavervanirAPI
        from market_data import VolanXMarketData

        # ENHANCED: Import the enhanced strategy
        try:
            from strategy_enhanced import VolanXEnhancedStrategy as VolanXStrategy
            self.logger.info("[ENGINE] Using ENHANCED strategy for 90% win rate")
        except ImportError:
            self.logger.warning("[ENGINE] Enhanced strategy not found, using standard")
            from strategy import VolanXStrategy  # Your original strategy class

        from risk_manager import VolanXRiskManager
        from position_monitor import PositionMonitor

        self.api = WavervanirAPI()
        self.market_data = VolanXMarketData(self.api)
        self.strategy = VolanXStrategy(config, self.market_data)
        self.risk_manager = VolanXRiskManager(config, self.api)
        self.position_monitor = PositionMonitor(
            self.api,
            self.config,
            self.risk_manager,
            self.market_data
        )

        # Position tracking
        self.active_positions = {}
        self.pending_symbols = set()
        self.processing_symbols = set()
        self.recent_orders = {}
        self.order_cooldown = 60

        # Enhanced tracking for 90% win rate
        self.high_confidence_trades = 0
        self.ml_confident_trades = 0
        self.pattern_matched_trades = 0
        self.trade_outcomes = deque(maxlen=100)  # Track recent outcomes

        # Position limit enforcement
        self.position_check_lock = threading.Lock()
        self.last_position_check = 0
        self.position_check_interval = 5

        # Rate limiters
        self.polygon_limiter = SmartRateLimiter(5, "Polygon")
        self.trader2b_limiter = SmartRateLimiter(20, "Trader2B")

        # Order queue
        self.order_queue = OrderQueue(config.api_requests_per_minute)

        # Trading state
        self.is_running = False
        self.trades_today = 0
        self.signals_found = 0
        self.signals_executed = 0
        self.scan_count = 0
        self.consecutive_no_trade_scans = 0
        self.position_limit_violations = 0

        # ENHANCED: Adjusted for lower frequency, higher quality
        self.min_scans_between_trades = 3  # Don't trade too frequently
        self.last_trade_time = None
        self.min_minutes_between_trades = 2  # Minimum 2 minutes between trades

        # Symbol rotation
        self.symbol_rotation = deque(config.symbols)
        self.last_scan_results = {}

        # Cache
        self.signal_cache = {}
        self.cache_duration = 30

        # Tasks
        self.main_task = None
        self.position_monitor_task = None
        self.capital_monitor_task = None
        self.emergency_position_task = None

        # Settings
        self.bypass_market_check = config.bypass_market_check
        self.minimum_trades_target = max(5, config.min_trades_per_day // 6)  # Expect fewer trades
        self.max_simultaneous_trades = self.MAX_POSITIONS
        self.force_trade_threshold = config.force_trade_after_scans * 2  # Double threshold
        self.symbols_per_batch = config.symbols_per_batch
        self.batch_delay = config.batch_delay

        # Performance
        self.engine_start_time = None
        self.last_trade_time = None
        self.trade_history = deque(maxlen=100)

        # Emergency flags
        self.emergency_stop_triggered = False
        self.position_limit_exceeded = False

        self.logger.info("[ENGINE] Enhanced engine initialized for 90% WIN RATE")
        self.logger.info(f"[ENGINE] Max positions: {self.MAX_POSITIONS}")
        self.logger.info(f"[ENGINE] Target trades: {self.minimum_trades_target} (quality over quantity)")
        self.logger.info(f"[ENGINE] Min time between trades: {self.min_minutes_between_trades} minutes")

    def is_market_open(self) -> Tuple[bool, str]:
        """Check if market is open"""
        if self.bypass_market_check:
            return True, "Market check bypassed"

        pacific = pytz.timezone('US/Pacific')
        now = datetime.now(pacific)

        # Check weekend
        if now.weekday() >= 5:
            return False, "Weekend - Market Closed"

        # Market hours in Pacific Time
        market_open = time(6, 30)  # 9:30 AM ET = 6:30 AM PT
        market_close = time(13, 0)  # 4:00 PM ET = 1:00 PM PT

        current_time = now.time()

        if current_time < market_open:
            return False, f"Pre-market - Opens at {market_open.strftime('%I:%M %p')} PT"
        elif current_time > market_close:
            return False, f"After-hours - Closed at {market_close.strftime('%I:%M %p')} PT"
        else:
            close_datetime = pacific.localize(datetime.combine(now.date(), market_close))
            minutes_until_close = (close_datetime - now).total_seconds() / 60
            return True, f"Market Open - Closes in {minutes_until_close:.0f} minutes"

    async def get_current_position_count(self) -> Tuple[int, int, int]:
        """Get accurate position counts"""
        try:
            positions = await asyncio.to_thread(self.api.get_positions)
            active_count = len(positions)
            self.active_positions = {p.get('symbol'): p for p in positions}
            pending_count = len(self.pending_symbols)
            total_count = active_count + pending_count
            return active_count, pending_count, total_count
        except Exception as e:
            self.logger.error(f"Error getting position count: {e}")
            return len(self.active_positions), len(self.pending_symbols), self.MAX_POSITIONS

    def track_order_success(self, order_data: Dict):
        """Track order success for ML learning and pattern recognition"""
        if 'pattern_hash' in order_data:
            # This will be used to update pattern success rates
            self.pattern_matched_trades += 1

        if order_data.get('ml_confidence', 0) > 0.6:
            self.ml_confident_trades += 1

        if order_data.get('win_probability', 0) >= 0.85:
            self.high_confidence_trades += 1

        self.logger.info(f"[TRACK] High confidence trades: {self.high_confidence_trades}, "
                         f"ML confident: {self.ml_confident_trades}, "
                         f"Pattern matched: {self.pattern_matched_trades}")

    async def emergency_position_monitor(self):
        """Monitor positions and enforce hard limits"""
        while self.is_running:
            try:
                active, pending, total = await self.get_current_position_count()

                if active > self.MAX_POSITIONS:
                    self.position_limit_violations += 1
                    self.logger.error(f"[VIOLATION] Position limit exceeded: {active}/{self.MAX_POSITIONS}")

                    if self.position_limit_violations >= 3:
                        self.logger.error("[EMERGENCY] Multiple position limit violations - STOPPING")
                        await self.trigger_emergency_stop()
                        break

                    excess = active - self.MAX_POSITIONS
                    self.logger.warning(f"[FIX] Closing {excess} excess positions")

                    positions = list(self.active_positions.values())
                    for i in range(excess):
                        if i < len(positions):
                            symbol = positions[i].get('symbol')
                            await asyncio.to_thread(
                                self.api.emergency_close_position,
                                symbol
                            )
                            await asyncio.sleep(2)

                elif total >= self.MAX_POSITIONS - 1:
                    self.logger.warning(f"[WARNING] Near position limit: {total}/{self.MAX_POSITIONS}")

                elif active <= self.MAX_POSITIONS:
                    if self.position_limit_violations > 0:
                        self.logger.info(f"[RESOLVED] Position count normalized: {active}/{self.MAX_POSITIONS}")
                        self.position_limit_violations = 0

                await asyncio.sleep(5)

            except Exception as e:
                self.logger.error(f"[MONITOR] Position monitor error: {e}")
                await asyncio.sleep(5)

    async def capital_monitor_loop(self):
        """Monitor capital usage"""
        while self.is_running:
            try:
                total_capital = self.risk_manager.calculate_actual_capital_in_use()
                total_with_pending = total_capital + self.order_queue.total_pending_value
                usage_pct = (total_with_pending / self.ABSOLUTE_MAX_CAPITAL) * 100
                active, pending, total_positions = await self.get_current_position_count()

                if usage_pct > 70:
                    self.logger.info(
                        f"[STATUS] Capital: ${total_with_pending:,.0f} ({usage_pct:.1f}%) | Positions: {active}/{self.MAX_POSITIONS}")

                if total_with_pending >= self.EMERGENCY_STOP_LEVEL:
                    self.logger.error(f"[EMERGENCY] Capital at ${total_with_pending:,.0f} - EMERGENCY STOP!")
                    await self.trigger_emergency_stop()
                    break
                elif total_with_pending >= self.SAFETY_LIMIT:
                    self.logger.warning(f"[CAPITAL] At safety limit: ${total_with_pending:,.0f}")

                await asyncio.sleep(10)

            except Exception as e:
                self.logger.error(f"[CAPITAL] Monitor error: {e}")
                await asyncio.sleep(10)

    async def trigger_emergency_stop(self):
        """Emergency stop all trading"""
        self.logger.error("=" * 60)
        self.logger.error("EMERGENCY STOP TRIGGERED")
        self.logger.error("=" * 60)

        self.is_running = False
        self.emergency_stop_triggered = True

        if self.order_queue.queue:
            while not self.order_queue.queue.empty():
                try:
                    self.order_queue.queue.get_nowait()
                except:
                    break

        if self.risk_manager:
            self.risk_manager.emergency_stop()

        self.logger.error("Emergency stop complete - all trading halted")

    async def start(self):
        """Start the trading engine"""
        self.is_running = True
        self.engine_start_time = datetime.now()
        self.order_queue.create_queue()

        self.logger.info("=" * 60)
        self.logger.info("VOLANX ENHANCED ENGINE STARTED - 90% WIN RATE MODE")
        self.logger.info("=" * 60)
        self.logger.info(f"Max Positions: {self.MAX_POSITIONS}")
        self.logger.info(f"Capital Limit: ${self.ABSOLUTE_MAX_CAPITAL:,.0f}")
        self.logger.info(f"Target: {self.minimum_trades_target} high-quality trades")
        self.logger.info(f"Symbols: {', '.join(self.config.symbols[:10])}")

        is_open, market_status = self.is_market_open()
        self.logger.info(f"[MARKET] {market_status}")

        # Start all monitoring tasks
        self.order_queue.processing_task = asyncio.create_task(
            self.order_queue.process_orders(self.api, self.logger, self.risk_manager, self)
        )
        self.position_monitor_task = asyncio.create_task(
            self.position_monitor.start_monitoring()
        )
        self.capital_monitor_task = asyncio.create_task(
            self.capital_monitor_loop()
        )
        self.emergency_position_task = asyncio.create_task(
            self.emergency_position_monitor()
        )
        self.main_task = asyncio.create_task(self.main_loop())

        await self.main_task

    async def main_loop(self):
        """Main trading loop optimized for high win rate"""
        self.logger.info("[LOOP] Enhanced main loop started - Quality over Quantity")

        while self.is_running:
            try:
                if self.emergency_stop_triggered:
                    self.logger.error("[LOOP] Emergency stop active - halting")
                    break

                is_open, market_status = self.is_market_open()
                if not is_open:
                    self.logger.info(f"[MARKET] {market_status}")
                    await asyncio.sleep(60)
                    continue

                active_positions, pending_positions, total_positions = await self.get_current_position_count()

                if active_positions >= self.MAX_POSITIONS:
                    self.logger.warning(f"[LIMIT] At maximum positions: {active_positions}/{self.MAX_POSITIONS}")
                    self.position_limit_exceeded = True
                    await asyncio.sleep(30)
                    continue
                else:
                    self.position_limit_exceeded = False

                available_slots = self.MAX_POSITIONS - total_positions

                self.logger.info(
                    f"[STATUS] Scan #{self.scan_count} | Active: {active_positions} | "
                    f"Pending: {pending_positions} | Available: {available_slots}")

                if available_slots <= 0:
                    self.logger.info(f"[FULL] No available slots")
                    await asyncio.sleep(20)
                    continue

                # ENHANCED: Check minimum time between trades
                if self.last_trade_time:
                    minutes_since_trade = (datetime.now() - self.last_trade_time).seconds / 60
                    if minutes_since_trade < self.min_minutes_between_trades:
                        self.logger.debug(
                            f"[COOLDOWN] {self.min_minutes_between_trades - minutes_since_trade:.1f} min until next trade")
                        await asyncio.sleep(30)
                        continue

                total_capital = self.risk_manager.calculate_actual_capital_in_use()
                total_with_pending = total_capital + self.order_queue.total_pending_value

                if total_with_pending >= self.SAFETY_LIMIT:
                    self.logger.warning(f"[CAPITAL] At safety limit: ${total_with_pending:,.0f}")
                    await asyncio.sleep(30)
                    continue

                can_trade, reason = self.risk_manager.check_risk_limits()
                if not can_trade:
                    self.logger.warning(f"[RISK] {reason}")
                    await asyncio.sleep(30)
                    continue

                if self.config.clear_cache_on_scan and self.scan_count % 10 == 0:
                    self.market_data.clear_cache()

                self.scan_count += 1

                excluded_symbols = set(self.active_positions.keys()) | self.pending_symbols | self.processing_symbols
                symbols_to_scan = self.select_symbols_to_scan(excluded_symbols)

                if not symbols_to_scan:
                    self.logger.info("[SCAN] No symbols available to scan")
                    await asyncio.sleep(20)
                    continue

                self.logger.info(
                    f"[SCAN #{self.scan_count}] Analyzing {len(symbols_to_scan)} symbols for HIGH-PROBABILITY setups...")
                opportunities = await self.scan_symbols(symbols_to_scan, excluded_symbols)

                if opportunities:
                    self.consecutive_no_trade_scans = 0
                    # ENHANCED: Be more selective
                    high_quality_opps = [o for o in opportunities if o.get('win_probability', 0) >= 0.80]

                    if high_quality_opps:
                        self.logger.info(
                            f"[QUALITY] Found {len(high_quality_opps)} ultra-high probability opportunities")
                        await self.execute_opportunities(high_quality_opps[:1], available_slots)  # Take only best one
                    else:
                        self.logger.info(
                            f"[FILTER] {len(opportunities)} opportunities found but none meet 80% threshold")
                else:
                    self.consecutive_no_trade_scans += 1
                    self.logger.info(
                        f"[SCAN] No high-probability opportunities ({self.consecutive_no_trade_scans} consecutive)")

                await self.update_pending_symbols()

                # ENHANCED: Slower scanning for quality
                if self.trades_today < self.minimum_trades_target:
                    await asyncio.sleep(self.config.update_interval * 1.5)  # Slower scanning
                else:
                    await asyncio.sleep(self.config.update_interval * 2)  # Even slower when target met

            except asyncio.CancelledError:
                self.logger.info("[LOOP] Main loop cancelled")
                break
            except Exception as e:
                self.logger.error(f"[LOOP] Error: {e}")
                await asyncio.sleep(10)

    def select_symbols_to_scan(self, excluded_symbols: set) -> List[str]:
        """Select symbols to scan"""
        self.symbol_rotation.rotate(1)
        available = [s for s in self.symbol_rotation if s not in excluded_symbols]

        if self.last_scan_results:
            available.sort(
                key=lambda s: self.last_scan_results.get(s, {}).get('score', 0),
                reverse=True
            )

        return available[:self.symbols_per_batch]

    async def scan_symbols(self, symbols: List[str], excluded_symbols: set) -> List[Dict]:
        """Scan symbols for opportunities"""
        opportunities = []

        for symbol in symbols:
            if symbol in excluded_symbols:
                self.logger.debug(f"[SCAN] Skipping {symbol} - excluded")
                continue

            cache_key = f"{symbol}_{datetime.now().minute}"
            if cache_key in self.signal_cache:
                cached = self.signal_cache[cache_key]
                if (datetime.now() - cached['time']).seconds < self.cache_duration:
                    if cached['signal']:
                        opportunities.append(cached['signal'])
                    continue

            await self.polygon_limiter.wait_if_needed()

            try:
                signal = await asyncio.to_thread(self.strategy.analyze_opportunity, symbol)

                if signal:
                    signal['symbol'] = symbol
                    opportunities.append(signal)
                    self.signals_found += 1

                    # Log high-quality signals
                    if signal.get('win_probability', 0) >= 0.85:
                        self.logger.info(
                            f"[HIGH-PROB] {symbol}: {signal['signal_type']} @ {signal['win_probability']:.1%}")

                self.signal_cache[cache_key] = {
                    'signal': signal,
                    'time': datetime.now()
                }

                self.last_scan_results[symbol] = signal if signal else {'score': 0}

            except Exception as e:
                self.logger.error(f"[SCAN] Error analyzing {symbol}: {e}")

        # Sort by probability and score
        opportunities.sort(key=lambda x: (x.get('win_probability', 0), x.get('score', 0)), reverse=True)

        if opportunities:
            self.logger.info(f"[SCAN] Found {len(opportunities)} total opportunities")
            # Log distribution
            above_85 = sum(1 for o in opportunities if o.get('win_probability', 0) >= 0.85)
            above_80 = sum(1 for o in opportunities if o.get('win_probability', 0) >= 0.80)
            self.logger.info(f"       85%+: {above_85} | 80%+: {above_80}")

        return opportunities

    async def execute_opportunities(self, opportunities: List[Dict], max_trades: int):
        """Execute opportunities with enhanced tracking"""
        executed = 0
        active, pending, total = await self.get_current_position_count()
        actual_available = self.MAX_POSITIONS - total
        max_trades = min(max_trades, actual_available)

        if max_trades <= 0:
            self.logger.warning(f"[EXECUTE] No slots available")
            return

        total_capital = self.risk_manager.calculate_actual_capital_in_use()

        if total_capital >= self.SAFETY_LIMIT:
            self.logger.error(f"[EXECUTE] At safety limit: ${total_capital:,.0f}")
            return

        for opp in opportunities:
            if executed >= max_trades:
                self.logger.info(f"[EXECUTE] Reached max trades for this scan: {executed}")
                break

            symbol = opp.get('symbol', 'Unknown')

            if symbol in self.active_positions or symbol in self.pending_symbols or symbol in self.processing_symbols:
                self.logger.debug(f"[EXECUTE] Skipping {symbol} - already tracked")
                continue

            current_capital = self.risk_manager.calculate_actual_capital_in_use()

            if current_capital >= self.SAFETY_LIMIT * 0.95:
                self.logger.warning(f"[EXECUTE] Approaching limit at ${current_capital:,.0f}")
                break

            position_size = self.risk_manager.calculate_position_size(opp)
            if position_size <= 0:
                self.logger.debug(f"[EXECUTE] No size allocated for {symbol}")
                continue

            position_value = position_size * opp.get('entry_price', 0)

            if current_capital + position_value > self.SAFETY_LIMIT:
                self.logger.warning(f"[EXECUTE] {symbol} would exceed safety limit")
                break

            self.processing_symbols.add(symbol)

            try:
                opp['quantity'] = position_size
                opp['position_value'] = position_value

                order_id = await self.order_queue.add_order(opp)

                self.pending_symbols.add(symbol)
                self.processing_symbols.discard(symbol)
                self.recent_orders[symbol] = datetime.now()
                self.last_trade_time = datetime.now()  # Track for cooldown

                executed += 1
                self.trades_today += 1

                self.logger.info(f"[QUEUED] HIGH-PROBABILITY: {symbol}")
                self.logger.info(f"         Size: {position_size} @ ${opp.get('entry_price', 0):.2f}")
                self.logger.info(f"         Win Prob: {opp.get('win_probability', 0):.1%}")
                self.logger.info(f"         Signal: {opp.get('signal_type', 'unknown')}")
                self.logger.info(
                    f"         Value: ${position_value:,.0f} | Total: ${current_capital + position_value:,.0f}")

                # Track for learning
                self.track_order_success(opp)

            except Exception as e:
                self.logger.error(f"[EXECUTE] Error queuing {symbol}: {e}")
                self.processing_symbols.discard(symbol)

    async def update_pending_symbols(self):
        """Update pending symbols based on actual positions"""
        try:
            positions = await asyncio.to_thread(self.api.get_positions)
            position_symbols = {pos.get('symbol') for pos in positions}
            completed_symbols = self.pending_symbols & position_symbols

            if completed_symbols:
                self.logger.info(f"[UPDATE] Orders filled for: {completed_symbols}")
                self.pending_symbols -= completed_symbols

            current_time = datetime.now()
            stale_symbols = set()
            for symbol in list(self.pending_symbols):
                if symbol in self.recent_orders:
                    age = (current_time - self.recent_orders[symbol]).total_seconds()
                    if age > 120:
                        stale_symbols.add(symbol)

            if stale_symbols:
                self.logger.warning(f"[CLEANUP] Removing stale pending: {stale_symbols}")
                self.pending_symbols -= stale_symbols

        except Exception as e:
            self.logger.error(f"[UPDATE] Error updating pending symbols: {e}")

    def stop(self):
        """Stop the engine"""
        self.is_running = False

        if self.position_monitor:
            self.position_monitor.stop_monitoring()

        if self.order_queue:
            self.order_queue.stop()

        tasks = [
            self.main_task,
            self.position_monitor_task,
            self.capital_monitor_task,
            self.emergency_position_task
        ]
        for task in tasks:
            if task and not task.done():
                task.cancel()

        self.logger.info("[ENGINE] Stopped")

    def emergency_stop(self):
        """Emergency stop all trading"""
        self.logger.warning("[EMERGENCY] Emergency stop activated!")
        self.emergency_stop_triggered = True
        self.stop()

        try:
            if self.risk_manager:
                self.risk_manager.emergency_stop()
        except Exception as e:
            self.logger.error(f"[EMERGENCY] Error: {e}")

        return len(self.active_positions)

    def get_status(self) -> Dict:
        """Get engine status with enhanced metrics"""
        try:
            active = len(self.active_positions)
            pending = len(self.pending_symbols)
            total = active + pending
            uptime = (datetime.now() - self.engine_start_time).seconds if self.engine_start_time else 0
            cache_size = len(self.signal_cache)
            risk_stats = self.risk_manager.get_statistics()
            position_stats = self.position_monitor.get_position_stats()
            total_capital = risk_stats.get('total_committed', 0) + self.order_queue.total_pending_value

            # Calculate win rate from recent trades
            if self.trade_outcomes:
                recent_wins = sum(1 for outcome in self.trade_outcomes if outcome)
                win_rate = (recent_wins / len(self.trade_outcomes)) * 100
            else:
                win_rate = 0

            return {
                'is_running': self.is_running,
                'uptime_seconds': uptime,
                'trades_today': self.trades_today,
                'signals_found': self.signals_found,
                'signals_executed': self.signals_executed,
                'scan_count': self.scan_count,
                'cache_size': cache_size,
                'consecutive_no_trades': self.consecutive_no_trade_scans,
                'minimum_trades_target': self.minimum_trades_target,
                'active_positions': active,
                'pending_positions': pending,
                'total_positions': total,
                'max_positions': self.MAX_POSITIONS,
                'position_limit_exceeded': self.position_limit_exceeded,
                'position_violations': self.position_limit_violations,
                'active_orders': len(self.order_queue.order_timestamps) if self.order_queue else 0,
                'total_capital_used': total_capital,
                'capital_limit': self.ABSOLUTE_MAX_CAPITAL,
                'safety_limit': self.SAFETY_LIMIT,
                'capital_usage_pct': (total_capital / self.ABSOLUTE_MAX_CAPITAL * 100),
                'emergency_stop_active': self.emergency_stop_triggered,
                'high_confidence_trades': self.high_confidence_trades,
                'ml_confident_trades': self.ml_confident_trades,
                'pattern_matched_trades': self.pattern_matched_trades,
                'current_win_rate': win_rate,
                'target_win_rate': 90.0,
                **risk_stats,
                **position_stats
            }
        except Exception as e:
            self.logger.error(f"Error getting status: {e}")
            return {
                'is_running': self.is_running,
                'trades_today': self.trades_today,
                'error': str(e)
            }
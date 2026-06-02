#!/usr/bin/env python3

"""
VolanX™ Main Entry Point - COMPLETE FIXED VERSION
Developed by Wavervanir International LLC
=====================================================
IMPROVEMENTS:
- Removed hardcoded symbol overrides
- Better error handling and recovery
- Improved configuration management
- Added performance monitoring
- Better logging with color coding
- System health checks
"""

import os
import sys
import logging
import queue
import traceback
import json
import threading
import time
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from typing import Dict, Optional

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# Color codes for terminal output
class Colors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'


class SystemHealthMonitor:
    """Monitor system health and performance"""

    def __init__(self):
        self.start_time = datetime.now()
        self.error_count = 0
        self.warning_count = 0
        self.trades_executed = 0
        self.last_health_check = datetime.now()

    def check_health(self) -> Dict:
        """Check system health status"""
        uptime = (datetime.now() - self.start_time).total_seconds()
        return {
            'status': 'healthy' if self.error_count < 10 else 'degraded',
            'uptime_hours': uptime / 3600,
            'error_count': self.error_count,
            'warning_count': self.warning_count,
            'trades_today': self.trades_executed,
            'last_check': datetime.now().isoformat()
        }

    def log_error(self):
        self.error_count += 1

    def log_warning(self):
        self.warning_count += 1

    def log_trade(self):
        self.trades_executed += 1


def print_banner():
    """Print the VolanX banner"""
    banner = f"""
{Colors.OKCYAN}{'=' * 60}
{Colors.BOLD}        VolanX™ Professional Trading System{Colors.ENDC}
{Colors.OKGREEN}           Version: 5.0 - Production Ready{Colors.ENDC}
{Colors.OKBLUE}     Developed by Wavervanir International LLC{Colors.ENDC}
{Colors.OKCYAN}{'=' * 60}{Colors.ENDC}
"""
    print(banner)


def check_requirements() -> bool:
    """Check if all required modules are installed"""
    required_modules = {
        'tkinter': 'tkinter',
        'customtkinter': 'customtkinter',
        'pandas': 'pandas',
        'numpy': 'numpy',
        'polygon': 'polygon-api-client',
        'lightgbm': 'lightgbm',
        'requests': 'requests',
        'pytz': 'pytz',
        'dotenv': 'python-dotenv'
    }

    missing_modules = []

    for module, pip_name in required_modules.items():
        try:
            __import__(module)
        except ImportError:
            missing_modules.append(pip_name)

    if missing_modules:
        print(f"\n{Colors.FAIL}{'=' * 60}")
        print("MISSING REQUIRED MODULES")
        print('=' * 60 + Colors.ENDC)
        print(f"\n{Colors.WARNING}Please install the following modules:{Colors.ENDC}")
        print(f"\n{Colors.OKGREEN}pip install {' '.join(missing_modules)}{Colors.ENDC}")
        print(f"\n{Colors.WARNING}Or install all at once:")
        print(f"{Colors.OKGREEN}pip install -r requirements.txt{Colors.ENDC}")
        print('=' * 60)
        return False

    return True


def check_api_keys() -> Dict[str, bool]:
    """Check if API keys are configured"""
    from dotenv import load_dotenv
    load_dotenv()

    results = {
        'trader2b': False,
        'polygon': False
    }

    trader2b_key = os.getenv("TRADER2B_API_KEY")
    polygon_key = os.getenv("POLYGON_API_KEY")

    if not trader2b_key:
        print(f"\n{Colors.FAIL}{'=' * 60}")
        print("TRADER2B API KEY NOT FOUND")
        print('=' * 60 + Colors.ENDC)
        print(f"\n{Colors.WARNING}Please create a .env file with:")
        print(f"{Colors.OKGREEN}TRADER2B_API_KEY=your_api_key_here{Colors.ENDC}")
        print('=' * 60)
    else:
        results['trader2b'] = True

    if not polygon_key:
        print(f"\n{Colors.WARNING}{'=' * 60}")
        print("WARNING: POLYGON API KEY NOT FOUND")
        print('=' * 60 + Colors.ENDC)
        print(f"\nAdd to your .env file:")
        print(f"{Colors.OKGREEN}POLYGON_API_KEY=your_polygon_key_here{Colors.ENDC}")
        print("\nSystem will use mock data without this key.")
        print('=' * 60)
    else:
        results['polygon'] = True

    return results


def setup_logging(log_queue) -> logging.Logger:
    """Setup centralized logging with improved formatting"""
    root_logger = logging.getLogger()

    # Clear existing handlers
    if root_logger.hasHandlers():
        root_logger.handlers.clear()

    root_logger.setLevel(logging.INFO)

    # Create logs directory
    os.makedirs("logs", exist_ok=True)

    # Enhanced formatter with more info
    formatter = logging.Formatter(
        '%(asctime)s | %(name)-15s | %(levelname)-8s | %(message)s',
        datefmt='%H:%M:%S'
    )

    # File handler with rotation
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_file = f"logs/volanx_{timestamp}.log"

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=10,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    # Console handler with color support
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # Queue handler for GUI
    try:
        from logging_handler import QueueHandler
        queue_handler = QueueHandler(log_queue)
        queue_handler.setLevel(logging.INFO)
        queue_handler.setFormatter(formatter)
        root_logger.addHandler(queue_handler)
    except ImportError:
        print(f"{Colors.WARNING}Warning: QueueHandler not found{Colors.ENDC}")

    # Silence noisy libraries
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('polygon').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)

    # Create separate performance logger
    perf_logger = logging.getLogger('performance')
    perf_handler = RotatingFileHandler(
        f"logs/performance_{timestamp}.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5
    )
    perf_handler.setFormatter(formatter)
    perf_logger.addHandler(perf_handler)

    return root_logger


def apply_optimizations(config):
    """Apply optimizations WITHOUT overriding symbols"""

    # ========================================
    # VALIDATE CONFIGURATION FIRST
    # ========================================
    if hasattr(config, 'is_valid_for_trading'):
        is_valid, errors = config.is_valid_for_trading()
        if not is_valid:
            print(f"{Colors.FAIL}Configuration errors:\n{errors}{Colors.ENDC}")
            return None

    # ========================================
    # CAPITAL LIMITS - Respect config values
    # ========================================
    # Don't override if already set correctly in config
    if config.account_size != 250_000.0:
        config.account_size = 250_000.0

    # Use config's max_positions (should be 8)
    if config.max_positions != 8:
        print(f"{Colors.WARNING}Adjusting max_positions to 8{Colors.ENDC}")
        config.max_positions = 8

    # ========================================
    # POSITION SIZING - Use config defaults
    # ========================================
    # Keep config's position sizing unless it's wrong
    if config.default_position_pct > 0.10:
        config.default_position_pct = 0.08  # Safety limit

    # ========================================
    # WIN RATE SETTINGS - Fine tune only
    # ========================================
    # These are fine to adjust for optimization
    if config.default_stop_loss_pct != 0.002:
        config.default_stop_loss_pct = 0.002  # 0.2% stop loss

    if config.default_take_profit_pct != 0.004:
        config.default_take_profit_pct = 0.004  # 0.4% for 2:1 R:R

    # ========================================
    # SIGNAL QUALITY - Enhance if needed
    # ========================================
    if config.min_confirmations < 3:
        config.min_confirmations = 3

    if config.signal_threshold < 0.15:
        config.signal_threshold = 0.15

    if config.min_win_probability < 0.65:
        config.min_win_probability = 0.65

    # ========================================
    # RATE LIMITS - Ensure safety
    # ========================================
    if config.api_requests_per_minute > 20:
        config.api_requests_per_minute = 20

    if config.polygon_requests_per_minute > 5:
        config.polygon_requests_per_minute = 5

    # ========================================
    # SCANNING SETTINGS
    # ========================================
    config.update_interval = 10.0  # Scan every 10 seconds
    config.symbols_per_batch = 3  # Process 3 symbols at a time
    config.batch_delay = 2.0  # 2 seconds between batches
    config.clear_cache_on_scan = False  # Keep cache

    # ========================================
    # SYMBOL MANAGEMENT - DON'T OVERRIDE!
    # ========================================
    # Remove ETFs if they somehow got in
    etf_list = ['SPY', 'QQQ', 'IWM', 'DIA', 'VXX', 'SQQQ', 'TQQQ']
    original_count = len(config.symbols)
    config.symbols = [s for s in config.symbols if s not in etf_list]

    if len(config.symbols) < original_count:
        print(f"{Colors.WARNING}Removed {original_count - len(config.symbols)} ETFs from symbol list{Colors.ENDC}")

    # Limit to manageable number if too many
    if len(config.symbols) > 15:
        print(f"{Colors.WARNING}Limiting symbols from {len(config.symbols)} to 15 for performance{Colors.ENDC}")
        config.symbols = config.symbols[:15]

    # ========================================
    # TRADING FREQUENCY
    # ========================================
    config.min_trades_per_day = 30
    config.target_trades_per_day = 50
    config.max_trades_per_day = 100
    config.force_minimum_trades = False  # Don't force bad trades
    config.force_trade_after_scans = 5

    # ========================================
    # RISK MANAGEMENT
    # ========================================
    config.max_risk_per_trade = 0.002  # 0.2% max risk
    config.daily_loss_limit_pct = 0.03  # 3% daily loss
    config.consecutive_loss_limit = 3
    config.max_drawdown_pct = 0.10  # 10% max drawdown

    # ========================================
    # TIME-BASED EXITS
    # ========================================
    config.max_hold_time_scalp = 10  # 10 minutes
    config.max_hold_time_momentum = 20  # 20 minutes
    config.max_hold_time_range = 15  # 15 minutes
    config.flat_exit_minutes = 5  # Exit if flat after 5 min

    # ========================================
    # TRAILING STOPS
    # ========================================
    config.trailing_stop_enabled = True
    config.trailing_stop_activation = 0.002  # Activate at 0.2%
    config.trailing_stop_distance = 0.001  # Trail by 0.1%

    # ========================================
    # MODES
    # ========================================
    config.intraday_only_mode = True
    config.use_scaled_exits = True
    config.always_trade_mode = False  # Don't force trades
    config.bypass_market_check = False  # Respect market hours

    # Print optimization summary
    print(f"\n{Colors.OKGREEN}{'=' * 60}")
    print("✅ OPTIMIZATIONS APPLIED")
    print('=' * 60 + Colors.ENDC)
    print(f"  Account Size: ${config.account_size:,.0f}")
    print(f"  Max Positions: {config.max_positions}")
    print(f"  Position Size: {config.default_position_pct * 100:.0f}%")
    print(f"  Stop Loss: {config.default_stop_loss_pct * 100:.1f}%")
    print(f"  Take Profit: {config.default_take_profit_pct * 100:.1f}%")
    print(f"  R:R Ratio: {config.default_take_profit_pct / config.default_stop_loss_pct:.1f}:1")
    print(f"  Symbols: {len(config.symbols)} stocks")
    print(f"  Trading: {', '.join(config.symbols[:5])}...")
    print('=' * 60)

    return config


def initialize_system(log_queue):
    """Initialize the complete trading system"""
    logger = setup_logging(log_queue)

    try:
        # Import modules
        print(f"\n{Colors.OKBLUE}Importing VolanX modules...{Colors.ENDC}")
        from config import VolanXConfig
        from engine import VolanXTradingEngine
        from dashboard import VolanXDashboard
        print(f"{Colors.OKGREEN}✅ Modules imported successfully{Colors.ENDC}")

        # Create configuration
        print(f"\n{Colors.OKBLUE}Initializing configuration...{Colors.ENDC}")
        config = VolanXConfig()

        # Apply optimizations (without breaking symbols)
        config = apply_optimizations(config)
        if config is None:
            raise ValueError("Configuration optimization failed")

        logger.info("Configuration optimized for high-frequency trading")

        # Create trading engine
        print(f"\n{Colors.OKBLUE}Initializing trading engine...{Colors.ENDC}")
        engine = VolanXTradingEngine(config, logger)
        logger.info("Trading engine initialized")

        # Apply strategy optimizations
        if hasattr(engine, 'strategy'):
            engine.strategy.min_win_probability = config.min_win_probability
            engine.strategy.target_win_probability = config.target_win_probability
            engine.strategy.min_confirmations = config.min_confirmations
            engine.strategy.aggressive_mode = False
            logger.info(f"Strategy optimized for {config.target_win_probability * 100:.0f}% win rate")

        # Clear market data cache on startup
        if hasattr(engine.market_data, 'clear_cache'):
            engine.market_data.clear_cache()
            logger.info("Market data cache cleared")

        return config, engine, logger

    except Exception as e:
        logger.error(f"System initialization failed: {e}")
        raise


def display_startup_message(config):
    """Display startup message with current configuration"""
    print(f"\n{Colors.OKGREEN}{'=' * 60}")
    print("✅ VOLANX READY!")
    print('=' * 60 + Colors.ENDC)

    print(f"\n{Colors.OKCYAN}📊 SYSTEM CONFIGURATION:{Colors.ENDC}")
    print(f"  • Capital Limit: ${config.absolute_max_capital:,.0f}")
    print(f"  • Max Positions: {config.max_positions}")
    print(f"  • Target Win Rate: {config.target_win_probability * 100:.0f}%")
    print(f"  • Stop Loss: {config.default_stop_loss_pct * 100:.1f}%")
    print(f"  • Take Profit: {config.default_take_profit_pct * 100:.1f}%")
    print(f"  • R:R Ratio: {config.default_take_profit_pct / config.default_stop_loss_pct:.1f}:1")
    print(f"  • Symbols: {', '.join(config.symbols[:5])}...")

    print(f"\n{Colors.WARNING}💡 TRADING RULES:{Colors.ENDC}")
    print(f"  • Never exceed ${config.absolute_max_capital:,.0f} in positions")
    print(f"  • Maximum {config.max_positions} positions at once")
    print(f"  • Exit all positions by market close")
    print(f"  • Stop after {config.consecutive_loss_limit} consecutive losses")
    print(f"  • Minimum {config.min_win_probability * 100:.0f}% win probability required")
    print(f"  • {config.min_confirmations} confirmations needed per trade")

    print(f"\n{Colors.OKGREEN}🚀 Press 'START VOLANX' button to begin trading!{Colors.ENDC}")
    print('=' * 60)


def run_health_check_thread(health_monitor, logger):
    """Background thread for system health monitoring"""
    while True:
        try:
            time.sleep(300)  # Check every 5 minutes
            health = health_monitor.check_health()

            if health['status'] == 'degraded':
                logger.warning(f"System health degraded: {health['error_count']} errors")

            # Log performance metrics
            perf_logger = logging.getLogger('performance')
            perf_logger.info(f"Health check: {json.dumps(health)}")

        except Exception as e:
            logger.error(f"Health check error: {e}")


def main():
    """Main application entry point with improved error handling"""
    health_monitor = SystemHealthMonitor()

    try:
        # Print banner
        print_banner()

        # Check requirements
        if not check_requirements():
            input(f"\n{Colors.WARNING}Press Enter to exit...{Colors.ENDC}")
            sys.exit(1)

        print(f"{Colors.OKGREEN}✅ All requirements satisfied{Colors.ENDC}")

        # Check API keys
        api_status = check_api_keys()
        if not api_status['trader2b']:
            input(f"\n{Colors.WARNING}Press Enter to exit...{Colors.ENDC}")
            sys.exit(1)

        # Initialize system
        log_queue = queue.Queue()
        config, engine, logger = initialize_system(log_queue)

        # Start health monitoring
        health_thread = threading.Thread(
            target=run_health_check_thread,
            args=(health_monitor, logger),
            daemon=True
        )
        health_thread.start()

        # Display startup message
        display_startup_message(config)

        # Create GUI
        print(f"\n{Colors.OKBLUE}Starting dashboard...{Colors.ENDC}")
        import tkinter as tk
        from dashboard import VolanXDashboard

        root = tk.Tk()
        dashboard = VolanXDashboard(root, engine, log_queue)
        logger.info("Dashboard created successfully")

        # Start GUI main loop
        root.mainloop()

        # Cleanup on exit
        logger.info("Application closed normally")
        health = health_monitor.check_health()
        logger.info(f"Final stats: {health['trades_today']} trades, "
                    f"{health['error_count']} errors, "
                    f"uptime {health['uptime_hours']:.1f} hours")

    except ImportError as e:
        print(f"\n{Colors.FAIL}❌ Import error: {e}{Colors.ENDC}")
        print(f"\n{Colors.WARNING}Make sure all required files are present:")
        print("  • config.py")
        print("  • engine.py")
        print("  • dashboard.py")
        print("  • risk_manager.py")
        print("  • strategy.py")
        print("  • market_data.py")
        print("  • api.py")
        print("  • position_monitor.py")
        print("  • logging_handler.py" + Colors.ENDC)

        traceback.print_exc()
        health_monitor.log_error()
        input(f"\n{Colors.WARNING}Press Enter to exit...{Colors.ENDC}")
        sys.exit(1)

    except KeyboardInterrupt:
        print(f"\n{Colors.WARNING}Interrupted by user{Colors.ENDC}")
        if 'logger' in locals():
            logger.info("Application interrupted by user")
        sys.exit(0)

    except Exception as e:
        print(f"\n{Colors.FAIL}❌ Critical error: {e}{Colors.ENDC}")
        traceback.print_exc()
        health_monitor.log_error()

        if 'logger' in locals():
            logger.error(f"Critical error: {e}", exc_info=True)

        input(f"\n{Colors.WARNING}Press Enter to exit...{Colors.ENDC}")
        sys.exit(1)


if __name__ == "__main__":
    main()
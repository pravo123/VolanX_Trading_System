# train_lgbm_model.py
#!/usr/bin/env python3

"""
VolanX™ LightGBM Model Training Script - FIXED FOR RATE LIMITS
Developed by Wavervanir International LLC
=====================================================
Fixed version with proper rate limit handling and delays
"""

import os
import time
import pandas as pd
import numpy as np
import lightgbm as lgb
from sklearn.model_selection import TimeSeriesSplit, GridSearchCV
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
import joblib
from datetime import datetime, timedelta
import warnings

# --- MODIFIED: Import WavervanirAPI to use Polygon.io ---
from api import WavervanirAPI

warnings.filterwarnings('ignore')


class VolanXModelTrainer:
    """Train and optimize LightGBM models for VolanX"""

    def __init__(self):
        self.models_dir = "models"
        os.makedirs(self.models_dir, exist_ok=True)

        # --- MODIFIED: API object for data fetching ---
        self.api = WavervanirAPI()

        # Best hyperparameters (will be tuned)
        self.best_params = {
            'objective': 'binary',
            'metric': 'binary_logloss',
            'boosting_type': 'gbdt',
            'num_leaves': 31,
            'learning_rate': 0.05,
            'feature_fraction': 0.9,
            'bagging_fraction': 0.8,
            'bagging_freq': 5,
            'verbose': -1,
            'min_data_in_leaf': 20,
            'max_depth': 5,
            'lambda_l1': 0.1,
            'lambda_l2': 0.1,
            'min_gain_to_split': 0.01,
            'feature_pre_filter': False
        }

    def fetch_training_data(self, symbols, days_back=30):
        """ #--- MODIFIED: Fetch historical data using WavervanirAPI (Polygon.io) ---# """
        print(f"Fetching data for {len(symbols)} symbols using Polygon.io API...")

        all_data = []

        for i, symbol in enumerate(symbols):
            print(f"[{i + 1}/{len(symbols)}] Downloading {symbol}...")

            # Use the existing API method to get data
            # The underlying API fetches 7 days of 5-minute data by default
            api_data = self.api.get_polygon_historical_data(symbol, interval="5m", period=f"{days_back}d")

            if api_data:
                df = pd.DataFrame(api_data)
                # Rename columns to match what the feature engineering function expects
                rename_map = {
                    'timestamp': 'Timestamp', 'open': 'Open', 'high': 'High',
                    'low': 'Low', 'close': 'Close', 'volume': 'Volume'
                }
                df.rename(columns=rename_map, inplace=True)

                if 'Timestamp' in df.columns:
                    df['Timestamp'] = pd.to_datetime(df['Timestamp'], unit='ms')
                    df.set_index('Timestamp', inplace=True)
                    df['Symbol'] = symbol
                    all_data.append(df)
                    print(f"  ✓ {len(df)} records")
                else:
                    print(f"  ✗ No 'Timestamp' column in data for {symbol}")
            else:
                print(f"  ✗ No data available for {symbol}")

            # Minimal delay to be safe with API calls
            time.sleep(1)

        if all_data:
            combined_data = pd.concat(all_data, ignore_index=False)
            print(f"\n✅ Total records collected: {len(combined_data)}")
            return combined_data
        else:
            print("\n❌ No data fetched!")
            return pd.DataFrame()

    def engineer_features(self, data):
        """Engineer exactly 53 features to match the strategy.py implementation"""
        features = pd.DataFrame(index=data.index)

        # === PRICE-BASED FEATURES (8 features) ===
        features['returns'] = data['Close'].pct_change()
        features['log_returns'] = np.log(data['Close'] / data['Close'].shift(1))
        features['high_low_ratio'] = data['High'] / data['Low']
        features['close_open_ratio'] = data['Close'] / data['Open']
        features['spread'] = (data['High'] - data['Low']) / data['Close']
        features['typical_price'] = (data['High'] + data['Low'] + data['Close']) / 3
        features['price_to_sma'] = data['Close'] / data['Close'].rolling(20).mean()
        features['momentum_5'] = data['Close'].pct_change(5)

        # === VOLUME FEATURES (5 features) ===
        features['volume_ma_20'] = data['Volume'].rolling(20).mean()
        features['volume_ratio'] = data['Volume'] / features['volume_ma_20']
        features['volume_change'] = data['Volume'].pct_change()
        features['volume_ma_5'] = data['Volume'].rolling(5).mean()
        features['volume_ma_10'] = data['Volume'].rolling(10).mean()

        # === RSI FEATURES (2 features) ===
        delta = data['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / loss.replace(0, 0.0001)
        features['rsi'] = 100 - (100 / (1 + rs))
        features['rsi_change'] = features['rsi'].diff()

        # === MOVING AVERAGES (4 features) ===
        features['sma_20'] = data['Close'].rolling(20).mean()
        features['ema_9'] = data['Close'].ewm(span=9, adjust=False).mean()
        features['ema_21'] = data['Close'].ewm(span=21, adjust=False).mean()
        features['ema_diff'] = features['ema_9'] - features['ema_21']

        # === BOLLINGER BANDS (2 features) ===
        bb_std = data['Close'].rolling(20).std()
        bb_upper = features['sma_20'] + (bb_std * 2)
        bb_lower = features['sma_20'] - (bb_std * 2)
        features['bb_position'] = (data['Close'] - bb_lower) / (bb_upper - bb_lower)
        features['bb_width'] = (bb_upper - bb_lower) / data['Close']

        # === MACD (3 features) ===
        exp1 = data['Close'].ewm(span=12, adjust=False).mean()
        exp2 = data['Close'].ewm(span=26, adjust=False).mean()
        features['macd'] = exp1 - exp2
        features['macd_signal'] = features['macd'].ewm(span=9, adjust=False).mean()
        features['macd_diff'] = features['macd'] - features['macd_signal']

        # === ROLLING FEATURES (16 features: 4 periods x 4 metrics) ===
        for period in [5, 10, 20, 50]:
            features[f'return_{period}'] = data['Close'].pct_change(period)
            features[f'volatility_{period}'] = features['returns'].rolling(period).std()
            features[f'high_{period}'] = data['High'].rolling(period).max() / data['Close'] - 1
            features[f'low_{period}'] = 1 - data['Low'].rolling(period).min() / data['Close']

        # === TIME FEATURES (6 features) ===
        if hasattr(data.index[0], 'hour'):
            features['hour'] = data.index.hour
            features['minute'] = data.index.minute
            features['day_of_week'] = data.index.dayofweek
        else:
            # Default values for daily data
            features['hour'] = 10
            features['minute'] = 30
            features['day_of_week'] = 1

        features['time_since_open'] = (features['hour'] - 9) * 60 + (features['minute'] - 30)
        features['time_to_close'] = (16 - features['hour']) * 60 - features['minute']
        features['momentum_10'] = data['Close'].pct_change(10)

        # === PATTERN FEATURES (3 features) ===
        features['doji'] = (abs(data['Close'] - data['Open']) / (data['High'] - data['Low'])).apply(
            lambda x: 1 if x < 0.1 else 0)
        features['hammer'] = ((data['High'] - data['Low']) > 3 * abs(data['Close'] - data['Open'])).astype(int) & \
                             (data['Close'] > data['Open']).astype(int)
        features['shooting_star'] = ((data['High'] - data['Low']) > 3 * abs(data['Close'] - data['Open'])).astype(int) & \
                                    (data['Close'] < data['Open']).astype(int)

        # === SUPPORT/RESISTANCE (2 features) ===
        features['distance_to_high_20'] = (data['High'].rolling(20).max() - data['Close']) / data['Close']
        features['distance_to_low_20'] = (data['Close'] - data['Low'].rolling(20).min()) / data['Close']

        # === MOMENTUM FEATURES (2 features) ===
        features['momentum_20'] = data['Close'].pct_change(20)
        features['volume_ma_50'] = data['Volume'].rolling(50).mean()

        # Fill NaN and infinity values
        features = features.fillna(method='ffill').fillna(0)
        features = features.replace([np.inf, -np.inf], 0)

        # Verify we have exactly 53 features
        print(f"  Features created: {len(features.columns)} (expected: 53)")

        if len(features.columns) != 53:
            print(f"  ⚠️ Feature count mismatch! Adjusting...")
            if len(features.columns) < 53:
                for i in range(53 - len(features.columns)):
                    features[f'padding_{i}'] = 0
            elif len(features.columns) > 53:
                features = features.iloc[:, :53]

        return features

    def create_labels(self, data, lookahead_bars=10, profit_threshold=0.003):
        """Create labels for training"""
        # Buy signal: price goes up by threshold in next N bars
        future_return = data['Close'].shift(-lookahead_bars) / data['Close'] - 1
        buy_labels = (future_return > profit_threshold).astype(int)

        # Sell signal: price goes down by threshold in next N bars
        sell_labels = (future_return < -profit_threshold).astype(int)

        return buy_labels, sell_labels

    def train_model(self, X_train, y_train, X_val, y_val, params, model_name="model"):
        """Train a LightGBM model"""
        train_data = lgb.Dataset(X_train, label=y_train)
        val_data = lgb.Dataset(X_val, label=y_val, reference=train_data)

        model = lgb.train(
            params,
            train_data,
            valid_sets=[val_data],
            num_boost_round=100,
            callbacks=[
                lgb.early_stopping(10),
                lgb.log_evaluation(0)
            ]
        )

        # Evaluate
        y_pred = (model.predict(X_val, num_iteration=model.best_iteration) > 0.5).astype(int)

        accuracy = accuracy_score(y_val, y_pred)
        precision = precision_score(y_val, y_pred, zero_division=0)
        recall = recall_score(y_val, y_pred, zero_division=0)
        f1 = f1_score(y_val, y_pred, zero_division=0)

        print(f"\n{model_name} Performance:")
        print(f"  Accuracy:  {accuracy:.4f}")
        print(f"  Precision: {precision:.4f}")
        print(f"  Recall:    {recall:.4f}")
        print(f"  F1 Score:  {f1:.4f}")

        return model, {
            'accuracy': accuracy,
            'precision': precision,
            'recall': recall,
            'f1': f1
        }

    def train_models(self, symbols=['SPY', 'QQQ', 'AAPL']):
        """Main training pipeline"""
        print("=" * 60)
        print("VolanX LightGBM Model Training")
        print("=" * 60)

        # 1. Fetch data
        data = self.fetch_training_data(symbols, days_back=30)

        if data.empty:
            print("\n❌ No data available for training!")
            print("\nTry the following:")
            print("1. Check your POLYGON_API_KEY in the .env file")
            print("2. Use fewer symbols (e.g., just ['SPY'])")
            print("3. Check your internet connection")
            return None, None

        # 2. Engineer features
        print("\n📊 Engineering features...")
        features = self.engineer_features(data)

        # 3. Create labels
        print("🎯 Creating labels...")
        buy_labels, sell_labels = self.create_labels(data)

        # 4. Remove NaN rows
        valid_idx = ~(buy_labels.isna() | sell_labels.isna() | features.isna().any(axis=1))
        X = features[valid_idx]
        y_buy = buy_labels[valid_idx]
        y_sell = sell_labels[valid_idx]

        if len(X) < 100:
            print(f"\n❌ Insufficient data for training ({len(X)} samples). Need at least 100.")
            return None, None

        print(f"\n📈 Training samples: {len(X)}")
        print(f"   Buy signals: {y_buy.sum()} ({y_buy.mean() * 100:.1f}%)")
        print(f"   Sell signals: {y_sell.sum()} ({y_sell.mean() * 100:.1f}%)")

        # 5. Split data
        split_idx = int(len(X) * 0.8)
        X_train = X[:split_idx]
        X_val = X[split_idx:]
        y_buy_train = y_buy[:split_idx]
        y_buy_val = y_buy[split_idx:]
        y_sell_train = y_sell[:split_idx]
        y_sell_val = y_sell[split_idx:]

        print(f"\n🔄 Training set: {len(X_train)} samples")
        print(f"   Validation set: {len(X_val)} samples")

        # 6. Train models (skip optimization for speed)
        print("\n" + "=" * 40)
        print("Training Buy Model")
        print("=" * 40)
        buy_model, buy_metrics = self.train_model(
            X_train, y_buy_train, X_val, y_buy_val,
            self.best_params, "Buy Model"
        )

        print("\n" + "=" * 40)
        print("Training Sell Model")
        print("=" * 40)
        sell_model, sell_metrics = self.train_model(
            X_train, y_sell_train, X_val, y_sell_val,
            self.best_params, "Sell Model"
        )

        # 7. Save models
        print("\n" + "=" * 40)
        print("💾 Saving Models")
        print("=" * 40)

        joblib.dump(buy_model, os.path.join(self.models_dir, "lgb_buy_model.pkl"))
        joblib.dump(sell_model, os.path.join(self.models_dir, "lgb_sell_model.pkl"))

        print(f"✅ Models saved to {self.models_dir}/")

        # 8. Show recommendations
        self.show_quick_recommendations(buy_metrics, sell_metrics)

        return buy_model, sell_model

    def show_quick_recommendations(self, buy_metrics, sell_metrics):
        """Show quick recommendations based on model performance"""
        print("\n" + "=" * 60)
        print("🎯 QUICK RECOMMENDATIONS")
        print("=" * 60)

        avg_f1 = (buy_metrics['f1'] + sell_metrics['f1']) / 2

        if avg_f1 > 0.6:
            print("\n✅ Models show GOOD predictive power")
            print("   • Use ML signals with 40-60% weight")
            print("   • Tighten stops when ML confidence > 70%")
        elif avg_f1 > 0.5:
            print("\n⚠️ Models show MODERATE predictive power")
            print("   • Use ML signals with 20-40% weight")
            print("   • Require traditional confirmation")
        else:
            print("\n❌ Models need more training data")
            print("   • Use ML signals with <20% weight")
            print("   • Gather more data and retrain weekly")

        print("\n📊 Next Steps:")
        print("1. Models are now saved in the 'models' directory")
        print("2. Run your main.py to start trading with ML")
        print("3. Monitor ML confidence scores in the logs")
        print("4. Retrain weekly with more data for better results")


def main():
    """Main training script"""
    print("\n" + "=" * 60)
    print("VolanX™ LightGBM Model Training")
    print("Using Polygon.io API")
    print("=" * 60 + "\n")

    trainer = VolanXModelTrainer()

    # Start with fewer symbols to avoid rate limits
    print("Starting with a small set of symbols...")
    symbols = ['SPY', 'QQQ', 'AAPL']  # Just 3 symbols

    print(f"Training with symbols: {symbols}")
    print("This will take a few seconds...\n")

    # Train models
    result = trainer.train_models(symbols)

    if result[0] is not None and result[1] is not None:
        print("\n" + "=" * 60)
        print("✅ Training Complete!")
        print("=" * 60)
        print("\nYour ML models are now ready to use!")
        print("The VolanX strategy will automatically load them.")
    else:
        print("\n" + "=" * 60)
        print("⚠️ Training incomplete - Please check errors above.")
        print("=" * 60)


if __name__ == "__main__":
    main()
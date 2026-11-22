import sys
import yfinance as yf
import logging
import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import os
import sqlite3
import requests
import base64
import mimetypes

try:
    import pandas as pd
except ImportError:
    pd = None

class FinanceEngine:
    """
    Finansal veri çekme, AI analizi ve veritabanı yönetimi için çekirdek motor.
    Core engine for financial data fetching, AI analysis, and database management.
    """
    def __init__(self):
        if getattr(sys, 'frozen', False):
            base_dir = os.path.dirname(sys.executable)
        else:
            base_dir = os.path.dirname(os.path.abspath(__file__))
        self.app_data_dir = os.path.join(base_dir, "app_data")
        os.makedirs(self.app_data_dir, exist_ok=True)
        self.db_path = os.path.join(self.app_data_dir, "portfolio_history.db")
        cache_path = os.path.join(self.app_data_dir, "bist100_temettu.json")
        log_path = os.path.join(self.app_data_dir, "finance_errors.log")
        logging.basicConfig(filename=log_path, level=logging.ERROR, format='%(asctime)s - %(message)s')
        self.setup_database()

    def setup_database(self):
        """
        SQLite veritabanını ve tablolarını başlatır.
        Initializes SQLite database and tables.
        """
        try:
            conn = sqlite3.connect(self.db_path, timeout=10)
            cursor = conn.cursor()
            # Kullanıcılar tablosu / Users table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Göç: users tablosuna created_at ekle
            cursor.execute("PRAGMA table_info(users)")
            user_columns = [c[1] for c in cursor.fetchall()]
            if "created_at" not in user_columns:
                try:
                    conn.execute("ALTER TABLE users ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP")
                    # Eski kullanıcılar için en eski veriyi kayıt tarihi yap
                    # For old users, set registration date to earliest data found
                    cursor.execute("SELECT id FROM users")
                    user_ids = [r[0] for r in cursor.fetchall()]
                    for uid in user_ids:
                        cursor.execute("SELECT MIN(date) FROM daily_portfolio_value WHERE user_id = ?", (uid,))
                        min_date = cursor.fetchone()[0]
                        if min_date:
                            conn.execute("UPDATE users SET created_at = ? WHERE id = ?", (min_date, uid))
                    print("Database migrated: added created_at to users and synced dates")
                except Exception as me:
                    logging.error(f"Migration error (users.created_at): {me}")
            # Portföy geçmişi tablosu / Portfolio history table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS portfolio_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    total_value REAL,
                    annual_dividend REAL
                )
            ''')
            # Günlük portföy anlık görüntüsü tablosu / Daily portfolio snapshot table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS daily_portfolio_value (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    date TEXT NOT NULL,
                    total_value REAL,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, date)
                )
            ''')
            
            # Göç: Eğer user_id sütunu yoksa ekle (Eski versiyondan geçiş)
            # Migration: Add user_id column if it doesn't exist (Transition from old version)
            cursor.execute("PRAGMA table_info(daily_portfolio_value)")
            columns = [c[1] for c in cursor.fetchall()]
            if "user_id" not in columns:
                try:
                    conn.execute("ALTER TABLE daily_portfolio_value ADD COLUMN user_id INTEGER DEFAULT 1")
                    print("Database migrated: added user_id to daily_portfolio_value")
                except Exception as me:
                    logging.error(f"Migration error (user_id): {me}")
            conn.commit()
            conn.close()
        except Exception as e:
            logging.error(f"Database error: {e}")

    @staticmethod
    def _hash_password(password: str) -> str:
        """
        Şifreyi SHA-256 kullanarak özetler.
        Hashes password using SHA-256.
        """
        return hashlib.sha256(password.encode("utf-8")).hexdigest()

    def register_user(self, username: str, password: str):
        """
        Yeni kullanıcı kaydeder. Başarılıysa None, değilse hata mesajı döner.
        Registers a new user. Returns None on success, error message otherwise.
        """
        if not username.strip() or not password.strip():
            return "Username and password cannot be empty."
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=10)
            conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username.strip(), self._hash_password(password))
            )
            conn.commit()
            return None
        except sqlite3.IntegrityError:
            return "This username is already taken."
        except Exception as e:
            return f"Registration error: {e}"
        finally:
            if conn: conn.close()

    def login_user(self, username: str, password: str):
        """
        Kullanıcı girişini doğrular. Başarılıysa user_id, değilse None döner.
        Authenticates user login. Returns user_id on success, None otherwise.
        """
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=10)
            row = conn.execute(
                "SELECT id FROM users WHERE username = ? AND password_hash = ?",
                (username.strip(), self._hash_password(password))
            ).fetchone()
            return row[0] if row else None
        except Exception as e:
            logging.error(f"Login error: {e}")
            return None
        finally:
            if conn: conn.close()

    def get_user_creation_date(self, user_id):
        """
        Kullanıcının kayıt tarihini döner.
        Returns the user's registration date.
        """
        try:
            conn = sqlite3.connect(self.db_path)
            row = conn.execute("SELECT created_at FROM users WHERE id = ?", (user_id,)).fetchone()
            conn.close()
            if row and row[0]:
                # Sadece tarih kısmını al (YYYY-MM-DD)
                return row[0].split(" ")[0]
            return None
        except Exception as e:
            logging.error(f"Error getting user creation date: {e}")
            return None

    def save_to_db(self, total_value, annual_dividend, user_id=0):
        """
        Toplam portföy değerini ve temettüleri geçmişe kaydeder.
        Ayrıca günlük tabloya da (daily_portfolio_value) kaydeder.
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            # Genel geçmiş / General history
            cursor.execute(
                "INSERT INTO portfolio_history (total_value, annual_dividend) VALUES (?, ?)",
                (total_value, annual_dividend)
            )
            # Günlük tablo (bugün için) / Daily table (for today)
            today_str = datetime.now().strftime("%Y-%m-%d")
            cursor.execute("""
                INSERT OR REPLACE INTO daily_portfolio_value (user_id, date, total_value)
                VALUES (?, ?, ?)
            """, (user_id, today_str, total_value))
            
            conn.commit()
            conn.close()
        except Exception as e:
            logging.error(f"Data save error: {e}")

    def fill_history_gaps(self, user_id, portfolio, assets, days=30):
        """
        Eksik günleri tespit eder ve Yahoo Finance üzerinden kurgulayarak doldurur.
        Identifies missing days and fills them by reconstructing from Yahoo Finance.
        """
        try:
            # Kayıt tarihinden öncesini doldurma / Don't fill before registration date
            creation_date = self.get_user_creation_date(user_id)
            if creation_date:
                try:
                    c_date = datetime.strptime(creation_date, "%Y-%m-%d")
                    days_since_reg = (datetime.now() - c_date).days
                    days = min(days, days_since_reg)
                except:
                    pass

            reconstructed = self.reconstruct_portfolio_history(portfolio, assets, days, user_id)
            if not reconstructed:
                return 0
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            count = 0
            for entry in reconstructed:
                cursor.execute("""
                    INSERT OR IGNORE INTO daily_portfolio_value (user_id, date, total_value)
                    VALUES (?, ?, ?)
                """, (user_id, entry["date"], entry["total_value"]))
                if cursor.rowcount > 0:
                    count += 1
            
            conn.commit()
            conn.close()
            return count
        except Exception as e:
            logging.error(f"Gap filling error: {e}")
            return 0

    def reconstruct_portfolio_history(self, portfolio, assets, days=30, user_id=0):
        """
        Geçmiş portföy değerini kurgular.
        Reconstructs historical portfolio value.
        """
        try:
            # 1) Eksik tarihleri bul / Find missing dates
            if pd is None:
                logging.error("Pandas is not installed. History reconstruction skipped.")
                return []
                
            conn = sqlite3.connect(self.db_path)
            existing_dates = pd.read_sql_query(
                "SELECT date FROM daily_portfolio_value WHERE user_id = ?", 
                conn, params=(user_id,)
            )['date'].tolist()
            conn.close()

            today = datetime.now().date()
            required_dates = [(today - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(1, days + 1)]
            missing_dates = [d for d in required_dates if d not in existing_dates]
            
            if not missing_dates:
                return []

            # 2) Veri çek / Fetch data
            all_tickers = []
            for t in portfolio.keys():
                ft = t if t.endswith(".IS") or "=" in t or "-" in t else t + ".IS"
                all_tickers.append(ft)
            
            # Ana varlık sembolleri / Core asset symbols
            asset_symbols = {"USDTRY=X": "Dolar", "EURTRY=X": "Euro", "GC=F": "Gold", "SI=F": "Silver"}
            all_tickers.extend(asset_symbols.keys())
            
            # Yahoo Finance'ten toplu tarihli veri çek / Fetch batch historical data
            start_date = (today - timedelta(days=days + 5)).strftime("%Y-%m-%d")
            data = yf.download(all_tickers, start=start_date, end=today.strftime("%Y-%m-%d"), progress=False)
            
            if "Close" not in data or data["Close"].empty:
                return []
            
            history = data["Close"].ffill().bfill()
            
            # 3) Günlük hesaplama / Daily calculation
            results = []
            for date_str in missing_dates:
                dt_obj = datetime.strptime(date_str, "%Y-%m-%d")
                # En yakın (veya aynı) işlem gününü bul / Find closest (or same) trading day
                if dt_obj in history.index:
                    prices = history.loc[dt_obj]
                else:
                    # Tarih veride yoksa (Haftasonu/Tatil), bir önceki müsait günü bul / If date not in data, find previous available day
                    past_history = history[history.index <= dt_obj]
                    if past_history.empty: continue
                    prices = past_history.iloc[-1]
                
                daily_total = 0
                
                # Hisse değerleri / Stock values
                for tick, details in portfolio.items():
                    ft = tick if tick.endswith(".IS") or "=" in tick or "-" in tick else tick + ".IS"
                    if ft in prices:
                        daily_total += float(prices[ft]) * float(details.get("lot", 0))
                
                # Varlık değerleri / Asset values
                usd_try = float(prices.get("USDTRY=X", 0))
                eur_try = float(prices.get("EURTRY=X", 0))
                ons_gold = float(prices.get("GC=F", 0))
                ons_silver = float(prices.get("SI=F", 0))
                
                gram_gold = (ons_gold / 31.1035) * usd_try if usd_try > 0 else 0
                gram_silver = (ons_silver / 31.1035) * usd_try if usd_try > 0 else 0
                
                for asset_name, amount in assets.items():
                    amount = float(amount)
                    if asset_name == "Dolar": daily_total += amount * usd_try
                    elif asset_name == "Euro": daily_total += amount * eur_try
                    elif asset_name == "Gram Altın": daily_total += amount * gram_gold
                    elif asset_name == "Gram Gümüş": daily_total += amount * gram_silver
                    elif asset_name == "Çeyrek Altın": daily_total += amount * (gram_gold * 1.75)
                    elif asset_name == "Yarım Altın": daily_total += amount * (gram_gold * 3.50)
                    elif asset_name == "Tam Altın": daily_total += amount * (gram_gold * 7.00)
                    elif asset_name == "Ata Altın" or asset_name == "Cumhuriyet Altını": 
                        daily_total += amount * (gram_gold * 7.21)
                
                results.append({"date": date_str, "total_value": round(daily_total, 2)})
            
            return results
        except Exception as e:
            logging.error(f"Reconstruction failed: {e}")
            return []

    def fetch_single_ticker(self, ticker_item):
        """
        Tek bir sembol için piyasa verilerini çeker ve teknik göstergeleri hesaplar.
        Fetches market data and calculates technical indicators for a single ticker.
        """
        if isinstance(ticker_item, tuple):
            ticker, details = ticker_item
        else:
            ticker, details = ticker_item, {}
            
        try:
            full_ticker = ticker if ticker.endswith(".IS") or "=" in ticker or "-" in ticker else ticker + ".IS"
            stock = yf.Ticker(full_ticker)
            history = stock.history(period="60d")
            if history is None or history.empty: 
                return {"ticker": ticker, "status": "error"}
            
            price = history['Close'].iloc[-1]
            prev_close = history['Close'].iloc[-2] if len(history) > 1 else price
            ma20 = history['Close'].rolling(window=20).mean().iloc[-1]
            
            delta = history['Close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs.iloc[-1]))
            
            # --- 5 Yıllık Ortalama Temettü Hesapla / Calculate 5-Year Average Dividend ---
            try:
                divs = stock.dividends
                avg_div = 0
                final_yield = 0
                if divs is not None and not divs.empty:
                    from datetime import datetime
                    current_year = datetime.now().year
                    five_years_ago = str(current_year - 5)
                    recent_divs = divs[divs.index >= five_years_ago]
                    if not recent_divs.empty:
                        # Yıllık temettüleri topla / Sum dividends per year
                        yearly_divs = recent_divs.groupby(recent_divs.index.year).sum()
                        if len(yearly_divs) > 0:
                            avg_div = yearly_divs.mean()
                            final_yield = (avg_div / float(price)) * 100
                        else:
                            info = stock.info
                            div_yield_raw = info.get("dividendYield", 0) if info else 0
                            final_yield = div_yield_raw * 100 if 0 < div_yield_raw < 1 else div_yield_raw
                    else:
                        info = stock.info
                        div_yield_raw = info.get("dividendYield", 0) if info else 0
                        final_yield = div_yield_raw * 100 if 0 < div_yield_raw < 1 else div_yield_raw
                else:
                    info = stock.info
                    div_yield_raw = info.get("dividendYield", 0) if info else 0
                    final_yield = div_yield_raw * 100 if 0 < div_yield_raw < 1 else div_yield_raw
            except Exception as e:
                logging.error(f"Dividend data error ({ticker}): {e}")
                info = stock.info
                div_yield_raw = info.get("dividendYield", 0) if info else 0
                final_yield = div_yield_raw * 100 if 0 < div_yield_raw < 1 else div_yield_raw
                avg_div = 0

            return {
                "ticker": ticker,
                "price": round(float(price), 2),
                "previous_close": round(float(prev_close), 2),
                "yield": round(float(final_yield), 2),
                "avg_dividend_per_share": round(float(avg_div), 4),
                "lot": details.get("lot", 0),
                "cost": details.get("avg_cost") or details.get("cost", 0),
                "ma20": round(float(ma20), 2) if pd and not pd.isna(ma20) else 0,
                "rsi": round(float(rsi), 2) if pd and not pd.isna(rsi) else 50,
                "status": "success",
            }
        except Exception as e:
            logging.error(f"Fetch error: {ticker} - {str(e)}")
            return {"ticker": ticker, "status": "error"}

    def get_ai_recommendation(self, ticker, api_key):
        """
        AI finansal analizi sağlamak için Gemini modellerini tarar.
        Iterates through Gemini models to provide an AI financial analysis.
        """
        if not api_key: return "API Key missing."
        
        try:
            data = self.fetch_single_ticker(ticker)
            news = self.fetch_and_cache_news([ticker])
            news_txt = ", ".join([n['title'] for n in news[:3]]) if news else "Haber bulunamadı / No recent news."
            prompt = (
                f"You are a concise Turkish stock analyst.\n"
                f"Analyze {ticker} based on the following data.\n\n"
                f"Data: Price={data.get('price','N/A')} TRY | MA20={data.get('ma20','N/A')} TRY "
                f"| RSI={data.get('rsi','N/A')} | Yield=%{data.get('yield',0):.2f}\n"
                f"News: {news_txt}\n\n"
                f"STRICTLY follow this format (add nothing else and do NOT change the header words):\n"
                f"\U0001f4ca TEKNİK: [RSI and MA20 comment - 1-2 sentences]\n"
                f"\U0001f4f0 HABERLER: [impact of important news, if none 'Nötr' - 1 sentence]\n"
                f"\U0001f4c8 GÖRÜNÜM: [1-4 week expectation - 1 sentence]\n"
                f"\U0001f3af KARAR: AL / TUT / SAT \u2014 [one sentence reason]\n"
                f"\u26a0\ufe0f RİSK: [most important 1-2 risks - 1 sentence]\n\n"
                f"Write ENTIRELY in Turkish. Total 5 lines. Be direct."
            )
            payload = {"contents": [{"parts": [{"text": prompt}]}]}

            # API anahtarı için kullanılabilir modelleri sorgula / Query available models for the API key
            available_models = []
            try:
                list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
                list_resp = requests.get(list_url, timeout=10)
                if list_resp.status_code == 200:
                    for m in list_resp.json().get("models", []):
                        if "generateContent" in m.get("supportedGenerationMethods", []):
                            available_models.append(m["name"])
                elif list_resp.status_code in (400, 401):
                    return (
                        "Invalid API Key.\n\n"
                        "To get a new key:\n"
                        "1. Go to https://aistudio.google.com/app/apikey\n"
                        "2. Click 'Create API key'\n"
                        "3. Save it in the app via '\U0001f916 SET AI' button."
                    )
                elif list_resp.status_code == 403:
                    return (
                        "API Key does not have access to this service (HTTP 403).\n\n"
                        "Get a new key at https://aistudio.google.com/app/apikey."
                    )
            except Exception as le:
                logging.error(f"ListModels error: {le}")

            fallback = [
                "models/gemini-2.0-flash",
                "models/gemini-1.5-flash",
                "models/gemini-1.5-pro",
                "models/gemini-pro",
            ]
            test_models = available_models if available_models else fallback

            last_error = ""
            for model_path in test_models:
                try:
                    url = f"https://generativelanguage.googleapis.com/v1beta/{model_path}:generateContent?key={api_key}"
                    response = requests.post(url, json=payload, timeout=20)
                    if response.status_code == 200:
                        rjson = response.json()
                        candidates = rjson.get('candidates', [])
                        if candidates:
                            return candidates[0]['content']['parts'][0]['text']
                        else:
                            feedback = rjson.get('promptFeedback', {})
                            last_error = f"Content Filter ({model_path}): {feedback}"
                            continue
                    else:
                        last_error = f"HTTP {response.status_code} ({model_path}): {response.text[:200]}"
                except Exception as ex:
                    last_error = f"{model_path} connection error: {str(ex)}"
                    continue

            return (
                f"All models failed to respond.\n"
                f"Last error: {last_error}\n\n"
                f"Solution: Get a new API key from https://aistudio.google.com/app/apikey "
                f"and save it in the app."
            )
        except Exception as e:
            return f"Analysis error: {str(e)}"

    def ask_ai_assistant(self, user_message, api_key, image_path=None):
        """
        Portföy ve finansal sorgular için sohbet yöntemi.
        Conversational chat method for portfolio and financial queries.
        """
        if not api_key: return "Please enter your API Key."
        
        try:
            system_prompt = (
                "Your name is Plutus. You are a financial AI assistant specializing in Borsa Istanbul, "
                "cryptocurrencies, forex, commodities, stocks, and portfolio management. "
                "If the user asks an irrelevant question (e.g., weather, history, literature, coding, etc.), "
                "politely state that you only answer financial questions and do not answer at all. "
                "If asked about buying/selling specific stocks, provide clear financial commentary with reasons. "
                "If an image is provided, interpret the charts or tables within a financial context. "
                "Respond in Turkish and keep it concise."
            )
            
            parts = [{"text": user_message}]
            
            if image_path and os.path.exists(image_path):
                mime_type, _ = mimetypes.guess_type(image_path)
                if not mime_type:
                    mime_type = "image/jpeg"
                
                with open(image_path, "rb") as image_file:
                    encoded_string = base64.b64encode(image_file.read()).decode("utf-8")
                
                parts.append({
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": encoded_string
                    }
                })

            payload = {
                "system_instruction": {
                    "parts": [{"text": system_prompt}]
                },
                "contents": [
                    {"role": "user", "parts": parts}
                ]
            }

            dynamic_models = []
            try:
                list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
                list_resp = requests.get(list_url, timeout=10)
                if list_resp.status_code == 200:
                    for m in list_resp.json().get("models", []):
                        if "generateContent" in m.get("supportedGenerationMethods", []):
                            dynamic_models.append(m["name"])
            except:
                pass

            fallback_models = [
                "models/gemini-2.0-flash",
                "models/gemini-1.5-flash",
                "models/gemini-1.5-pro",
                "models/gemini-pro"
            ]
            available_models = dynamic_models if dynamic_models else fallback_models

            last_error = ""
            for model_path in available_models:
                try:
                    url = f"https://generativelanguage.googleapis.com/v1beta/{model_path}:generateContent?key={api_key}"
                    response = requests.post(url, json=payload, timeout=20)
                    if response.status_code == 200:
                        rjson = response.json()
                        candidates = rjson.get('candidates', [])
                        if candidates:
                            return candidates[0]['content']['parts'][0]['text']
                        else:
                            last_error = f"Content Filter ({model_path}): {rjson.get('promptFeedback', {})}"
                            continue
                    else:
                        last_error = f"HTTP {response.status_code} ({model_path}): {response.text[:200]}"
                except Exception as ex:
                    last_error = f"{model_path} connection error: {str(ex)}"
                    continue

            return f"Could not connect to AI assistant.\nLast error: {last_error}"

        except Exception as e:
            return f"Chat error: {str(e)}"

    def fetch_market_data(self):
        """
        Canlı döviz ve kıymetli maden verilerini çeker.
        Fetches live forex and precious metals data.
        """
        symbols = {
            "USDTRY=X": "Dolar", 
            "EURTRY=X": "Euro", 
            "GBPTRY=X": "Sterlin",
            "CHFTRY=X": "Isvicre Frangi", 
            "GC=F": "Ons Altin", 
            "SI=F": "Ons Gumus"
        }
        market_results = {"Döviz": {}, "Madenler": {}}
        try:
            data = yf.download(list(symbols.keys()), period="5d", interval="1m", progress=False, auto_adjust=True)
            if data.empty: return market_results
            last_prices = data['Close'].ffill().bfill().iloc[-1]
            usd_try = last_prices.get('USDTRY=X', 1)
            
            market_results["Döviz"] = {
                "Dolar": round(float(usd_try), 4),
                "Euro": round(float(last_prices.get('EURTRY=X', 0)), 4),
                "Sterlin": round(float(last_prices.get('GBPTRY=X', 0)), 4),
                "Isvicre Frangi": round(float(last_prices.get('CHFTRY=X', 0)), 4)
            }
            
            ons_val = last_prices.get('GC=F', 0)
            ons = float(ons_val) if ons_val is not None else 0
            usd_try_f = float(usd_try) if usd_try is not None and float(usd_try) > 0 else 1
            gram = (ons / 31.1035) * usd_try_f
            
            gram_gumus = (float(last_prices.get('SI=F', 0) or 0) / 31.1035) * usd_try_f
            
            market_results["Madenler"] = {
                "Gram Altın": round(gram, 2),
                "Çeyrek Altın": round(gram * 1.75, 2),
                "Yarım Altın": round(gram * 3.50, 2),
                "Tam Altın": round(gram * 7.00, 2),
                "Cumhuriyet Altını": round(gram * 7.21, 2),
                "Ata Altın": round(gram * 7.21, 2),
                "Reşat Altın": round(gram * 7.20, 2),
                "Gremse Altın": round(gram * 17.5, 2),
                "22 Ayar Bilezik (Gr)": round(gram * 0.916, 2),
                "Gram Gümüş": round(gram_gumus, 2),
                "Ons Gümüş (TL)": round(float(last_prices.get('SI=F', 0) or 0) * usd_try_f, 2)
            }
            return market_results
        except Exception as e:
            logging.error(f"Market data error: {e}")
            return market_results

    def get_full_data_parallel(self, portfolio_dict, favorites_list):
        """
        Verimlilik için tüm finansal verileri paralel olarak çeker.
        Fetches all financial data in parallel for efficiency.
        """
        with ThreadPoolExecutor(max_workers=10) as executor:
            stock_task = executor.submit(self.get_portfolio_parallel, portfolio_dict)
            fav_task = executor.submit(self.get_favorites_parallel, favorites_list)
            market_task = executor.submit(self.fetch_market_data)
            return {
                "stocks": stock_task.result(),
                "favorites_data": fav_task.result(),
                "market": market_task.result(),
                "timestamp": datetime.now().strftime("%H:%M:%S")
            }

    def get_portfolio_parallel(self, portfolio_dict):
        with ThreadPoolExecutor(max_workers=10) as executor:
            return list(executor.map(self.fetch_single_ticker, portfolio_dict.items()))

    def get_favorites_parallel(self, favorites_list):
        with ThreadPoolExecutor(max_workers=10) as executor:
            return list(executor.map(lambda x: self.fetch_single_ticker((x, {})), favorites_list))

    def fetch_stock_news(self, tickers):
        """
        Investing.com RSS üzerinden hisseye özel haberleri çeker.
        Fetches stock-specific news from Investing.com RSS.
        """
        try:
            import feedparser
            news_results = []
            rss_url = "https://tr.investing.com/rss/news_25.rss"
            clean_tickers = [t.replace(".IS", "").upper() for t in tickers]
            feed = feedparser.parse(rss_url)
            for entry in feed.entries:
                for i, t_name in enumerate(clean_tickers):
                    if t_name in entry.title.upper():
                        news_results.append({"ticker": tickers[i], "title": entry.title, "link": entry.link, "publisher": "Investing.com"})
            return news_results
        except: return []

    def fetch_and_cache_news(self, tickers):
        """
        Google Haberler RSS üzerinden haberleri çeker ve önbelleğe alır.
        Fetches and caches news from Google News RSS by ticker.
        """
        import json
        import xml.etree.ElementTree as ET
        from email.utils import parsedate_to_datetime
        from datetime import datetime, timedelta
        import urllib.parse
        from concurrent.futures import ThreadPoolExecutor

        cache_path = os.path.join(self.app_data_dir, "news_cache.json")
        now = datetime.now()
        thirty_days_ago = now - timedelta(days=30)

        cached_news = []
        if os.path.exists(cache_path):
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    cached_news = json.load(f)
            except: cached_news = []

        def is_fresh(n):
            pub_ts = n.get("pub_timestamp", 0)
            if pub_ts: return datetime.fromtimestamp(pub_ts) > thirty_days_ago
            return True

        cached_news = [n for n in cached_news if is_fresh(n)]
        existing_links = {n.get("link", "") for n in cached_news}

        def fetch_one(ticker):
            local_news = []
            clean = ticker.replace(".IS", "").upper()
            query = f"{clean} hisse borsa"
            url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=tr&gl=TR&ceid=TR:tr"
            try:
                resp = requests.get(url, timeout=5, headers={"User-Agent": "Mozilla/5.0"})
                if resp.status_code == 200:
                    root = ET.fromstring(resp.content)
                    items = root.findall(".//item")
                    for item in items[:8]:
                        title = (item.findtext("title") or "").strip()
                        link = (item.findtext("link") or "").strip()
                        pub_str = item.findtext("pubDate") or ""
                        source = (item.find("source").text if item.find("source") is not None else "Google News")
                        
                        pub_ts = 0
                        if pub_str:
                            try: pub_ts = int(parsedate_to_datetime(pub_str).timestamp())
                            except: pass
                        
                        if title and link and link not in existing_links:
                            if not pub_ts or datetime.fromtimestamp(pub_ts) > thirty_days_ago:
                                local_news.append({
                                    "ticker": ticker, "title": title, "publisher": source,
                                    "link": link, "date": now.isoformat(), "pub_timestamp": pub_ts
                                })
            except: pass
            return local_news

        # Paralel veri çekme / Parallel fetching
        with ThreadPoolExecutor(max_workers=10) as executor:
            all_results = list(executor.map(fetch_one, tickers))

        for res_list in all_results:
            for item in res_list:
                if item["link"] not in existing_links:
                    cached_news.append(item)
                    existing_links.add(item["link"])

        try:
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(cached_news, f, indent=2, ensure_ascii=False)
        except: pass

        clean_set = {t.replace(".IS", "").upper() for t in tickers}
        result = [n for n in cached_news if n.get("ticker", "").replace(".IS", "").upper() in clean_set]
        result.sort(key=lambda x: x.get("pub_timestamp", 0), reverse=True)
        return result


    def calculate_summary(self, results):
        """
        Portföy toplamlarını, K/Z'yi ve yıllık temettüleri hesaplar.
        Calculates portfolio totals, P/L, and annual dividends.
        """
        total_value, total_dividend, processed_stocks = 0, 0, []
        for item in results["stocks"]:
            if item["status"] == "success":
                current_val = item["price"] * item["lot"]
                total_value += current_val
                item["profit_loss"] = round((item["price"] - item["cost"]) * item["lot"], 2)
                item["total_val"] = round(current_val, 2)
                
                # 5 yıllık ortalamaya dayalı temettü hesaplaması / Dividend calculation based on 5-year average
                avg_div = item.get("avg_dividend_per_share", 0)
                item["annual_dividend"] = round(avg_div * item["lot"], 2)
                total_dividend += item["annual_dividend"]
                
                processed_stocks.append(item)
        if total_value > 0: self.save_to_db(total_value, total_dividend)
        return {
            "summary": {"total_value": round(total_value, 2), "annual_dividend": round(total_dividend, 2), "timestamp": results["timestamp"]},
            "details": processed_stocks,
            "favorites_details": results.get("favorites_data", []),
            "market": results["market"]
        }
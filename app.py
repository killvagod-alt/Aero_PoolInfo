import streamlit as st
from web3 import Web3
import math
import json

# --- Constants & ABI ---
# --- 常數與 ABI ---
RPC_OPTIONS = [
    "https://base.rpc.sentio.xyz",
    "https://base.api.pocket.network",
    "https://1rpc.io/base",
    "https://mainnet.base.org"
]
DEFAULT_POOL = "0xa41Bc0AFfbA7Fd420d186b84899d7ab2aC57fcD1" # AERO/USDC 預設地址

ERC20_ABI = [
    {"constant": True, "inputs": [], "name": "symbol", "outputs": [{"name": "", "type": "string"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "type": "function"},
]

AERO_POOL_ABI = [
    {"inputs": [], "name": "token0", "outputs": [{"internalType": "address", "name": "", "type": "address"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "token1", "outputs": [{"internalType": "address", "name": "", "type": "address"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "liquidity", "outputs": [{"internalType": "uint128", "name": "", "type": "uint128"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "slot0", "outputs": [
        {"internalType": "uint160", "name": "sqrtPriceX96", "type": "uint160"},
        {"internalType": "int24", "name": "tick", "type": "int24"},
        {"internalType": "uint16", "name": "observationIndex", "type": "uint16"},
        {"internalType": "uint16", "name": "observationCardinality", "type": "uint16"},
        {"internalType": "uint16", "name": "observationCardinalityNext", "type": "uint16"},
        {"internalType": "bool", "name": "unlocked", "type": "bool"}
    ], "stateMutability": "view", "type": "function"},
]

# --- 數學函數 ---

def sqrt_price_x96_to_price(sqrtPriceX96, decimals0, decimals1):
    price = (sqrtPriceX96 / (2**96)) ** 2
    return price * (10**decimals0 / 10**decimals1)

def calc_amount0(L, sqrtA, sqrtB):
    if sqrtA > sqrtB: sqrtA, sqrtB = sqrtB, sqrtA
    return L * (sqrtB - sqrtA) / (sqrtA * sqrtB)

def calc_amount1(L, sqrtA, sqrtB):
    if sqrtA > sqrtB: sqrtA, sqrtB = sqrtB, sqrtA
    return L * (sqrtB - sqrtA)

# --- 應用介面 ---

st.set_page_config(page_title="Aerodrome CL 流動性查詢", layout="wide")

# 強制暗色系與自定義樣式
st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap');

    /* 全域設定 */
    .stApp {
        background: radial-gradient(circle at top right, #1e293b, #0f172a, #020617);
        color: #f8fafc;
        font-family: 'Inter', sans-serif;
    }

    /* 側邊欄優化 */
    [data-testid="stSidebar"] {
        background-color: rgba(15, 23, 42, 0.95);
        border-right: 1px solid rgba(51, 65, 85, 0.5);
    }
    [data-testid="stSidebarNav"] { background-color: transparent; }
    [data-testid="stSidebar"] label {
        color: #94a3b8 !important;
        font-size: 0.85rem !important;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }

    /* 標題霓虹漸層 */
    h1 {
        background: linear-gradient(90deg, #38bdf8, #818cf8, #c084fc);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-weight: 800 !important;
        letter-spacing: -0.02em;
    }

    /* 卡片設計 (玻璃擬態) */
    .stMetric, .stAlert, div[data-testid="stVerticalBlock"] > div[style*="background-color"] {
        background: rgba(30, 41, 59, 0.5) !important;
        backdrop-filter: blur(12px);
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        border-radius: 16px !important;
        box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.37);
    }

    /* 按鈕優化 */
    .stButton>button {
        background: linear-gradient(90deg, #0ea5e9, #2563eb) !important;
        color: white !important;
        border: none !important;
        padding: 0.6rem 1.5rem !important;
        border-radius: 12px !important;
        font-weight: 600 !important;
        transition: all 0.3s ease !important;
        box-shadow: 0 4px 12px rgba(37, 99, 235, 0.3);
    }
    .stButton>button:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 20px rgba(37, 99, 235, 0.5);
        filter: brightness(1.1);
    }

    /* 輸入框樣式 */
    .stNumberInput input, .stTextInput input {
        background-color: rgba(15, 23, 42, 0.6) !important;
        border: 1px solid rgba(51, 65, 85, 0.8) !important;
        border-radius: 10px !important;
        color: #f1f5f9 !important;
    }
    
    /* 調亮 Metric 與 Info 文字 */
    [data-testid="stMetricValue"] div { color: #ffffff !important; }
    [data-testid="stMetricLabel"] div { color: #cbd5e1 !important; }
    .stAlert p, .stAlert span { color: #f8fafc !important; }

    /* 結果區塊顏色強化 */
    .token0-card { border-left: 5px solid #06b6d4 !important; }
    .token1-card { border-left: 5px solid #ec4899 !important; }
    </style>
    """, unsafe_allow_html=True)

st.title("🛸 Aerodrome Slipstream 深度分析儀")
st.markdown("查詢 Base 鏈上集中流動性池中，特定區間內「實際等待交易的代幣數量」。")

# 側邊欄設定
st.sidebar.header("🛠️ 環境配置")
rpc_url = st.sidebar.selectbox("Base RPC 節點", RPC_OPTIONS, index=0)
custom_rpc = st.sidebar.text_input("自定義 RPC (若有)", placeholder="https://...")
final_rpc = custom_rpc if custom_rpc else rpc_url

pool_address = st.sidebar.text_input("池子合約地址 (Pool Address)", DEFAULT_POOL)

# 初始化 session state
if 'lp_input' not in st.session_state:
    st.session_state.lp_input = 1.0001
if 'up_input' not in st.session_state:
    st.session_state.up_input = 1.0002

# 價格區間輸入
st.subheader("🎯 價格區間設定")
col1, col2 = st.columns(2)
with col1:
    lower_price_input = st.number_input("價格下限 (Lower Price)", 
                                       value=st.session_state.lp_input, 
                                       format="%.8f", 
                                       step=0.0001, 
                                       key="lp_input")
with col2:
    upper_price_input = st.number_input("價格上限 (Upper Price)", 
                                       value=st.session_state.up_input, 
                                       format="%.8f", 
                                       step=0.0001, 
                                       key="up_input")

def fetch_current_state():
    try:
        w3_temp = Web3(Web3.HTTPProvider(final_rpc))
        if w3_temp.is_connected():
            pool_contract_temp = w3_temp.eth.contract(address=w3_temp.to_checksum_address(pool_address), abi=AERO_POOL_ABI)
            t0 = pool_contract_temp.functions.token0().call()
            t1 = pool_contract_temp.functions.token1().call()
            d0 = w3_temp.eth.contract(address=t0, abi=ERC20_ABI).functions.decimals().call()
            d1 = w3_temp.eth.contract(address=t1, abi=ERC20_ABI).functions.decimals().call()
            s0 = pool_contract_temp.functions.slot0().call()
            curr_p = sqrt_price_x96_to_price(s0[0], d0, d1)
            # 根據使用者要求：取小數位後 4 位
            # 例如 1.000342 -> 下限 1.0003, 上限 1.0004
            lp = math.floor(curr_p * 10000) / 10000
            up = lp + 0.0001
            
            st.session_state.lp_input = lp
            st.session_state.up_input = up
            st.session_state.last_fetched_price = curr_p
    except Exception as e:
        st.error(f"獲取狀態失敗: {e}")

st.button("🔄 獲取當前市價並自動校準區間", on_click=fetch_current_state)
if 'last_fetched_price' in st.session_state:
    st.success(f"✅ 已獲取當前市價: **{st.session_state.last_fetched_price:.8f}**，並已自動填入下方區間。")

st.markdown("---")

if st.button("🚀 查詢流動性深度 (Query Liquidity)", type="primary"):
    # 這裡直接使用 input 值，因為 Streamlit 的 number_input 會即時更新
    lp = lower_price_input
    up = upper_price_input
    
    try:
        w3 = Web3(Web3.HTTPProvider(final_rpc))
        if not w3.is_connected():
            st.error("無法連接至 RPC，請檢查節點位址。")
            st.stop()

        pool_addr = w3.to_checksum_address(pool_address)
        pool_contract = w3.eth.contract(address=pool_addr, abi=AERO_POOL_ABI)

        # 1. 讀取數據
        t0_addr = pool_contract.functions.token0().call()
        t1_addr = pool_contract.functions.token1().call()
        t0_contract = w3.eth.contract(address=t0_addr, abi=ERC20_ABI)
        t1_contract = w3.eth.contract(address=t1_addr, abi=ERC20_ABI)

        sym0 = t0_contract.functions.symbol().call()
        dec0 = t0_contract.functions.decimals().call()
        sym1 = t1_contract.functions.symbol().call()
        dec1 = t1_contract.functions.decimals().call()

        slot0 = pool_contract.functions.slot0().call()
        sqrtX96_curr = slot0[0]
        curr_tick = slot0[1]
        L_active = pool_contract.functions.liquidity().call()

        # 2. 數學計算
        curr_p = sqrt_price_x96_to_price(sqrtX96_curr, dec0, dec1)
        ratio = (10**dec0 / 10**dec1)
        
        sqrtP_curr = sqrtX96_curr / (2**96)
        sqrtP_lower = math.sqrt(lp / ratio)
        sqrtP_upper = math.sqrt(up / ratio)

        # Tick 轉換
        def p_to_tick(p, r):
            return int(math.log(p / r, 1.0001)) if p > 0 else 0

        tick_l = p_to_tick(lp, ratio)
        tick_u = p_to_tick(up, ratio)

        amt0, amt1 = 0, 0
        if sqrtP_curr < sqrtP_lower:
            amt0 = calc_amount0(L_active, sqrtP_lower, sqrtP_upper)
        elif sqrtP_curr > sqrtP_upper:
            amt1 = calc_amount1(L_active, sqrtP_lower, sqrtP_upper)
        else:
            amt0 = calc_amount0(L_active, sqrtP_curr, sqrtP_upper)
            amt1 = calc_amount1(L_active, sqrtP_lower, sqrtP_curr)

        # 4. 活躍流動性價值計算 (根據用戶要求使用 Token 2 / Token1 作為基準)
        # 公式: (Token 2 數量) + (Token 1 數量 * 當前價格) 
        # 注意: curr_p 是 Token2/Token1 (即 sym1/sym0)，所以 amt0 * curr_p = Token2 價值
        t0_val_in_t1 = (amt0 / (10**dec0)) * curr_p
        t1_val = amt1 / (10**dec1)
        total_active_val_t1 = t0_val_in_t1 + t1_val

        # 3. 顯示結果
        st.success("查詢成功！")
        
        st.subheader("📊 市場現況")
        m_c1, m_c2, m_c3 = st.columns(3)
        m_c1.metric("當前價格", f"{curr_p:.8f}", f"{sym1}/{sym0}")
        m_c2.metric("當前 Tick", f"{curr_tick}")
        m_c3.metric(f"活躍流動性價值 ({sym0})", f"{total_active_val_t1:,.2f}")

        st.subheader("🎯 區間分析")
        r_c1, r_c2 = st.columns(2)
        r_c1.info(f"**下限價格:** {lp:.8f} (Tick: `{tick_l}`)")
        r_c2.info(f"**上限價格:** {up:.8f} (Tick: `{tick_u}`)")

        st.subheader("💰 區間內待成交數量")
        res1, res2 = st.columns(2)
        
        with res1:
            st.markdown(f"""
            <div class="token0-card" style="background: rgba(30, 41, 59, 0.4); padding: 25px; border-radius: 16px; border: 1px solid rgba(255,255,255,0.1); backdrop-filter: blur(10px);">
                <h4 style="margin:0; color:#94a3b8; font-size: 0.9rem; text-transform: uppercase;">{sym0} 數量</h4>
                <h2 style="color: #22d3ee; margin:10px 0; font-size: 2.2rem; font-weight: 700;">{amt0 / (10**dec0):,.6f}</h2>
                <code style="font-size: 0.75rem; color: #64748b; background: rgba(0,0,0,0.2); padding: 4px 8px; border-radius: 6px;">{t0_addr[:10]}...{t0_addr[-8:]}</code>
            </div>
            """, unsafe_allow_html=True)

        with res2:
            st.markdown(f"""
            <div class="token1-card" style="background: rgba(30, 41, 59, 0.4); padding: 25px; border-radius: 16px; border: 1px solid rgba(255,255,255,0.1); backdrop-filter: blur(10px);">
                <h4 style="margin:0; color:#94a3b8; font-size: 0.9rem; text-transform: uppercase;">{sym1} 數量</h4>
                <h2 style="color: #f472b6; margin:10px 0; font-size: 2.2rem; font-weight: 700;">{amt1 / (10**dec1):,.6f}</h2>
                <code style="font-size: 0.75rem; color: #64748b; background: rgba(0,0,0,0.2); padding: 4px 8px; border-radius: 6px;">{t1_addr[:10]}...{t1_addr[-8:]}</code>
            </div>
            """, unsafe_allow_html=True)
        
        st.markdown("---")
        st.warning("**備註：** 以上數量基於池子目前的「活躍流動性 (Active Liquidity)」計算。這代表該區間內最核心的訂單深度。若需查詢跨越多個 Tick 的完整深度累積，建議使用 TickLens 或 Subgraph 服務。")

    except Exception as e:
        st.error(f"查詢過程中發生錯誤: {e}")
        st.exception(e)

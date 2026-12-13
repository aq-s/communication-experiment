import csv
from datetime import datetime
import io
import os
import time
from google import genai
import pandas as pd
import streamlit as st

# --- 設定 ---
DEBUG_MODE = False  # 本番APIを使うため False に設定
DEFAULT_PATTERN_ID = "4cje"
GOOGLE_FORM_URL = "https://docs.google.com/forms/d/e/1FAIpQLSekARmTUFboDkoR2POSGtdjnpZgABLNCL_6pOeA-t1bMvm-sw/viewform?usp=header"  # 必要に応じて実験終了後のGoogleフォームURLを設定してください

# ★ GitHubの images/question1.jpg 〜 question6.jpg の Raw URL を設定してください
# 例: "https://raw.githubusercontent.com/aq-s/communication-experiment/main/images/question1.jpg"
RAW_IMAGE_URLS = {
    "question1.jpg": (
        "https://raw.githubusercontent.com/aq-s/communication-experiment/main/question1.jpg"
    ),
    "question2.jpg": (
        "https://raw.githubusercontent.com/aq-s/communication-experiment/main/question2.jpg"
    ),
    "question3.jpg": (
        "https://raw.githubusercontent.com/aq-s/communication-experiment/main/question3.jpg"
    ),
    "question4.jpg": (
        "https://raw.githubusercontent.com/aq-s/communication-experiment/main/question4.jpg"
    ),
    "question5.jpg": (
        "https://raw.githubusercontent.com/aq-s/communication-experiment/main/question5.jpg"
    ),
    "question6.jpg": (
        "https://raw.githubusercontent.com/aq-s/communication-experiment/main/question6.jpg"
    ),
}


def build_pattern_configs(image_urls: dict) -> dict:
  """12通りのカウンターバランス対応表（P01〜P12）を構築する"""
  q1 = image_urls.get("question1.jpg", "").strip()
  q2 = image_urls.get("question2.jpg", "").strip()
  q3 = image_urls.get("question3.jpg", "").strip()
  q4 = image_urls.get("question4.jpg", "").strip()
  q5 = image_urls.get("question5.jpg", "").strip()
  q6 = image_urls.get("question6.jpg", "").strip()

  return {
      "P01": {
          "label": "P01（ペア1・システムあり先攻：Q1 → Q2）",
          "pair": "ペア1",
          "order": "app_first",
          "app_image_url": q1,
          "control_image_url": q2,
      },
      "P02": {
          "label": "P02（ペア1・システムあり先攻：Q2 → Q1）",
          "pair": "ペア1",
          "order": "app_first",
          "app_image_url": q2,
          "control_image_url": q1,
      },
      "P03": {
          "label": "P03（ペア1・システムなし先攻：Q1 → Q2）",
          "pair": "ペア1",
          "order": "control_first",
          "app_image_url": q2,
          "control_image_url": q1,
      },
      "P04": {
          "label": "P04（ペア1・システムなし先攻：Q2 → Q1）",
          "pair": "ペア1",
          "order": "control_first",
          "app_image_url": q1,
          "control_image_url": q2,
      },
      "P05": {
          "label": "P05（ペア2・システムあり先攻：Q3 → Q4）",
          "pair": "ペア2",
          "order": "app_first",
          "app_image_url": q3,
          "control_image_url": q4,
      },
      "P06": {
          "label": "P06（ペア2・システムあり先攻：Q4 → Q3）",
          "pair": "ペア2",
          "order": "app_first",
          "app_image_url": q4,
          "control_image_url": q3,
      },
      "P07": {
          "label": "P07（ペア2・システムなし先攻：Q3 → Q4）",
          "pair": "ペア2",
          "order": "control_first",
          "app_image_url": q4,
          "control_image_url": q3,
      },
      "P08": {
          "label": "P08（ペア2・システムなし先攻：Q4 → Q3）",
          "pair": "ペア2",
          "order": "control_first",
          "app_image_url": q3,
          "control_image_url": q4,
      },
      "P09": {
          "label": "P09（ペア3・システムあり先攻：Q5 → Q6）",
          "pair": "ペア3",
          "order": "app_first",
          "app_image_url": q5,
          "control_image_url": q6,
      },
      "P10": {
          "label": "P10（ペア3・システムあり先攻：Q6 → Q5）",
          "pair": "ペア3",
          "order": "app_first",
          "app_image_url": q6,
          "control_image_url": q5,
      },
      "P11": {
          "label": "P11（ペア3・システムなし先攻：Q5 → Q6）",
          "pair": "ペア3",
          "order": "control_first",
          "app_image_url": q6,
          "control_image_url": q5,
      },
      "P12": {
          "label": "P12（ペア3・システムなし先攻：Q6 → Q5）",
          "pair": "ペア3",
          "order": "control_first",
          "app_image_url": q5,
          "control_image_url": q6,
      },
  }


PATTERN_CONFIGS = build_pattern_configs(RAW_IMAGE_URLS)

def resolve_pattern_id() -> tuple[str, bool]:
  """URLパラメータ ?pattern=P01〜P12 を解決し、(パターンID, フォールバックしたか) を返す"""
  raw_param = st.query_params.get("pattern", "")
  if isinstance(raw_param, list):
    raw_param = raw_param[0] if raw_param else ""
  normalized = str(raw_param).strip().upper()
  if normalized in PATTERN_CONFIGS:
    return normalized, False
  return DEFAULT_PATTERN_ID, True

def get_gemini_api_key_by_slot() -> tuple[str, str]:
  """URLパラメータ ?api=1,2,3... に応じてSecrets/環境変数からAPIキーを取得する"""
  raw_api = st.query_params.get("api", "")
  if isinstance(raw_api, list):
    raw_api = raw_api[0] if raw_api else ""
  slot = str(raw_api).strip().upper() or DEFAULT_API_SLOT

  # 例: GEMINI_API_KEY_1, GEMINI_API_KEY_2 ... を優先的に探す
  secret_key_name = f"GEMINI_API_KEY_{slot}"
  try:
    if secret_key_name in st.secrets and st.secrets[secret_key_name]:
      return st.secrets[secret_key_name], slot
    if "GEMINI_API_KEY" in st.secrets and st.secrets["GEMINI_API_KEY"]:
      return st.secrets["GEMINI_API_KEY"], f"{slot}(fallback:GEMINI_API_KEY)"
  except Exception:
    pass

  env_val = os.environ.get(secret_key_name) or os.environ.get("GEMINI_API_KEY", "")
  return env_val, slot


API_KEY, active_api_slot = get_gemini_api_key_by_slot()
try:
  client = genai.Client(api_key=API_KEY) if API_KEY else None
except Exception:
  client = None

active_pattern_id, used_fallback = resolve_pattern_id()
active_config = PATTERN_CONFIGS[active_pattern_id]
FIXED_ORDER = active_config["order"]
PATTERN_NAME = active_config["label"]
APP_TOPIC_IMAGE_URL = active_config["app_image_url"]
CONTROL_TOPIC_IMAGE_URL = active_config["control_image_url"]

st.set_page_config(
    page_title=f"比較実験システム - {PATTERN_NAME}",
    layout="centered",
)

# --- サイドバー（実験管理メニュー） ---
with st.sidebar:
  st.header("🛠️ 実験管理メニュー")
  st.caption(f"現在のURL設定: {PATTERN_NAME}")
  st.caption(f"実施順序: {FIXED_ORDER} / お題群: {active_config['pair']}")
  st.write("研究・実験用のデータ管理を行います。")

  if not API_KEY:
    st.warning(
        "APIキーが未設定です。Streamlit Community Cloud の "
        "Settings > Secrets に `GEMINI_API_KEY` を設定してください。"
    )

  # モデル確認用ボタン
  if st.button("🔍 利用可能モデル一覧を確認"):
    if client:
      try:
        models = client.models.list()
        for m in models:
          st.write(m.name)
      except Exception as e:
        st.error(f"モデル一覧の取得に失敗: {e}")
    else:
      st.error("clientが初期化されていません。APIキーを確認してください。")

  csv_file = "experiment_results.csv"
  if os.path.exists(csv_file):
    df_existing = pd.read_csv(csv_file, encoding="utf-8-sig")
    st.info(f"現在の蓄積データ数: {len(df_existing)} 件")

    with open(csv_file, "rb") as f:
      st.download_button(
          label="📥 蓄積CSVをダウンロード",
          data=f,
          file_name="experiment_results.csv",
          mime="text/csv",
          key="sidebar_download",
      )

    st.write("---")
    confirm_reset = st.checkbox("蓄積データをリセットする権利を有効化")
    if confirm_reset:
      if st.button("⚠️ データを完全に削除（初期化）する", type="primary"):
        os.remove(csv_file)
        st.success("実験データをリセットしました！")
        st.rerun()
  else:
    st.caption(
        "※各自のPCから実行する場合は、完了画面のダウンロードボタンからCSVを提出してください。"
    )


st.title("比較実験システム")
st.caption(PATTERN_NAME)


# --- 被験者IDの初期値用関数 ---
def get_default_participant_id():
  csv_path = "experiment_results.csv"
  if not os.path.exists(csv_path):
    return "P01"
  try:
    df_tmp = pd.read_csv(csv_path, encoding="utf-8-sig")
    if len(df_tmp) == 0:
      return "P01"
    if "被験者ID" in df_tmp.columns:
      nums = (
          df_tmp["被験者ID"]
          .astype(str)
          .str.extract(r"(\d+)")[0]
          .dropna()
          .astype(int)
      )
      if len(nums) > 0:
        return f"P{nums.max() + 1:02d}"
    return f"P{len(df_tmp) + 1:02d}"
  except Exception:
    return "P01"


# --- 状態の初期化 ---
if "stage" not in st.session_state:
  st.session_state.stage = "start"

st.session_state.pattern_id = active_pattern_id
st.session_state.experiment_order = FIXED_ORDER

if "ai_habit" not in st.session_state:
  st.session_state.ai_habit = 3

if "reason_fragments" not in st.session_state:
  st.session_state.reason_fragments = []
if "other_fragments" not in st.session_state:
  st.session_state.other_fragments = []
if "target" not in st.session_state:
  st.session_state.target = ""
if "requirement" not in st.session_state:
  st.session_state.requirement = ""

if "reason_counter" not in st.session_state:
  st.session_state.reason_counter = 0
if "other_counter" not in st.session_state:
  st.session_state.other_counter = 0

if "start_time" not in st.session_state:
  st.session_state.start_time = None

if "participant_id" not in st.session_state:
  st.session_state.participant_id = get_default_participant_id()

# 【システムあり用データ】
if "app_time_sec" not in st.session_state:
  st.session_state.app_time_sec = 0
if "app_result_text" not in st.session_state:
  st.session_state.app_result_text = ""
if "app_submitted_text" not in st.session_state:
  st.session_state.app_submitted_text = ""
if "app_submit_area_nonce" not in st.session_state:
  st.session_state.app_submit_area_nonce = 0
if "app_surveys" not in st.session_state:
  st.session_state.app_surveys = {}

# 【システムなし（自由記述・AIチャット）用データ】
if "control_time_sec" not in st.session_state:
  st.session_state.control_time_sec = 0
if "control_chat_history" not in st.session_state:
  st.session_state.control_chat_history = []
if "control_result_text" not in st.session_state:
  st.session_state.control_result_text = ""
if "control_surveys" not in st.session_state:
  st.session_state.control_surveys = {}

# app_result 用の修正履歴・修正モード
if "app_revision_history" not in st.session_state:
  st.session_state.app_revision_history = []
if "is_revising_app_text" not in st.session_state:
  st.session_state.is_revising_app_text = False

# 提出用CSVの保持
if "result_csv_bytes" not in st.session_state:
  st.session_state.result_csv_bytes = None
if "result_csv_filename" not in st.session_state:
  st.session_state.result_csv_filename = ""

if "sys_chat_history" not in st.session_state:
  st.session_state.sys_chat_history = []
if "sys_turn_count" not in st.session_state:
  st.session_state.sys_turn_count = 0

# --- API呼び出し用関数 ---
def get_ai_response(prompt):
  if DEBUG_MODE:
    return (
        "【デバッグモード】AIが以下のプロンプトを受け取りました：\n\n"
        + prompt
    )
  else:
    if client is None:
      return "エラー: clientが初期化されていません。APIキーを確認してください。"

    max_retries = 3
    wait_sec = 2
    for attempt in range(max_retries):
      try:
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite", contents=prompt
        )
        return response.text
      except Exception as e:
        if "503" in str(e) or "UNAVAILABLE" in str(e):
          if attempt < max_retries - 1:
            time.sleep(wait_sec)
            wait_sec *= 2
            continue
        return f"APIエラーが発生しました: {e}"
          
def record_system_interaction(user_input_summary: str, ai_output: str):
  if "sys_chat_history" not in st.session_state:
    st.session_state.sys_chat_history = []
  if "sys_turn_count" not in st.session_state:
    st.session_state.sys_turn_count = 0

  st.session_state.sys_turn_count += 1
  st.session_state.sys_chat_history.append({
      "turn": st.session_state.sys_turn_count,
      "user": user_input_summary,
      "assistant": ai_output,
  })

# =========================================================
# ステップ0: スタート画面（被験者ID入力 ＆ 事前アンケート）
# =========================================================
if st.session_state.stage == "start":
  st.subheader("実験へのご協力ありがとうございます")

  if used_fallback and st.query_params.get("pattern"):
    st.warning(
        f"URLパラメータ `?pattern={st.query_params.get('pattern')}` は未定義のため、"
        f"初期設定（{DEFAULT_PATTERN_ID}）を適用しています。"
    )

  first_step_text = (
      "【1/2】システムあり ➔ 【2/2】システムなし"
      if FIXED_ORDER == "app_first"
      else "【1/2】システムなし ➔ 【2/2】システムあり"
  )

  st.info(
      f"本URLは **{PATTERN_NAME}** 専用です。\n\n"
      f"実施順序：**{first_step_text}**\n\n"
      "「システムあり（構造化入力支援）」と「システムなし（自由記述＆AIチャット利用可）」の"
      "2つの条件で文章作成を行っていただきます。ご都合の良いタイミングで進めてください。"
  )

  participant_id_input = st.text_input(
      "学籍番号を入力してください",
      value=st.session_state.participant_id,
      key="participant_id_input",
  )
  st.session_state.participant_id = (
      participant_id_input.strip() or get_default_participant_id()
  )

  st.write("---")

  st.subheader("事前アンケート：AI利用習慣について")
  ai_habit_input = st.radio(
      "Q. 日常生活や学業における「生成AI（ChatGPT, Geminiなど）」の利用頻度について、最も当てはまるものを選んでください。",
      options=[1, 2, 3, 4, 5],
      format_func=lambda x: {
          1: "1: まったく利用したことがない",
          2: "2: ほとんど利用しない",
          3: "3: 月に数回程度利用する",
          4: "4: 週に2〜3回程度利用する",
          5: "5: ほぼ毎日利用している",
      }[x],
      index=2,
  )
  st.session_state.ai_habit = ai_habit_input

  st.write("---")

  if st.button(
      "▶️ 次へ進む（【1/2】お題の確認へ）",
      type="primary",
      use_container_width=True,
  ):
    st.session_state.stage = (
        "app_ready" if FIXED_ORDER == "app_first" else "control_ready"
    )
    st.rerun()


# =========================================================
# 【条件A】システムあり：お題読み込み・開始待機フェーズ
# =========================================================
elif st.session_state.stage == "app_ready":
  step_label = "【1/2】" if FIXED_ORDER == "app_first" else "【2/2】"
  st.subheader(f"{step_label} 提案手法（システムあり条件）のお題確認")
  st.warning("⏳ まだ時間計測は始まっていません。")
  st.info(
      "下のボタンからお題画像を**別タブ**で開き、状況と目的をしっかり確認してください。\n\n"
      "お題を確認し、文章作成を始める準備が整ったら「文章作成を開始する」ボタンを押してください（押した瞬間から時間計測が始まります）。"
  )

  st.markdown("#### 🖼️ お題画像の確認")
  if APP_TOPIC_IMAGE_URL:
    st.link_button(
        "🔗 お題画像を別タブで開く",
        url=APP_TOPIC_IMAGE_URL,
        use_container_width=True,
        type="secondary",
    )
    st.caption(
        "※別タブでお題画像が開きます。確認が終わったらこのタブに戻って作成を開始してください。"
    )
  else:
    st.warning(
        f"お題画像URLが未設定です（`{active_pattern_id}` のシステムあり用）。"
        "コード上部の `RAW_IMAGE_URLS` にGitHubのRaw画像URLを設定してください。"
    )

  st.write("---")

  if st.button(
      "⏱️ お題を確認したので文章作成を開始する",
      type="primary",
      use_container_width=True,
  ):
    st.session_state.start_time = time.time()
    st.session_state.stage = "app_input"
    st.rerun()


# =========================================================
# 【条件A】システムあり：入力フェーズ
# =========================================================
elif st.session_state.stage == "app_input":
  step_label = "【1/2】" if FIXED_ORDER == "app_first" else "【2/2】"
  st.subheader(f"{step_label} 情報の構造的入力（システムあり条件）")

  if st.session_state.start_time is not None:
    current_elapsed = int(time.time() - st.session_state.start_time)
    st.success(
        f"⏱️ 計測中...（経過時間: {current_elapsed // 60} 分"
        f" {current_elapsed % 60} 秒）"
    )

  if APP_TOPIC_IMAGE_URL:
    st.link_button(
        "🔗 お題画像を別タブで再確認する",
        url=APP_TOPIC_IMAGE_URL,
    )

  user_role = st.selectbox(
      "あなたの立場を選んでください",
      ["大学生", "社会人", "大学院生・研究者", "アルバイト・パート", "その他"],
      key="app_role_select",
  )

  if user_role == "その他":
    user_role_custom = st.text_input(
        "具体的な立場を入力してください", key="app_role_custom"
    )
    current_role = user_role_custom if user_role_custom else "一般"
  else:
    current_role = user_role
  st.session_state.current_role = current_role

  mode = st.radio(
      "送信手段を選んでください",
      ["チャット（LINEなど）", "メール"],
      key="app_mode_selection",
  )
  st.session_state.mode = mode

  target = st.text_input(
      "相手",
      value=st.session_state.target,
      key="app_target_input",
  )
  st.session_state.target = target

  requirement = st.text_input(
      "要件",
      value=st.session_state.requirement,
      key="app_req_input",
  )
  st.session_state.requirement = requirement

  st.write("---")

  reason_key = f"reason_input_{st.session_state.reason_counter}"

  def add_reason_from_key():
    val = st.session_state.get(reason_key, "").strip()
    if val:
      st.session_state.reason_fragments.append(val)
      st.session_state.reason_counter += 1

  st.text_input(
      "理由や背景（入力後 Enter キーまたは下のボタンで追加）",
      key=reason_key,
      on_change=add_reason_from_key,
  )
  if st.button("理由を追加", key="add_reason_btn"):
    add_reason_from_key()
    st.rerun()

  for i, fragment in enumerate(st.session_state.reason_fragments):
    col1, col2 = st.columns([0.9, 0.1])
    col1.info(f"【理由】{fragment}")
    if col2.button("×", key=f"del_reason_{i}"):
      st.session_state.reason_fragments.pop(i)
      st.rerun()

  st.write("---")

  other_key = f"other_input_{st.session_state.other_counter}"

  def add_other_from_key():
    val = st.session_state.get(other_key, "").strip()
    if val:
      st.session_state.other_fragments.append(val)
      st.session_state.other_counter += 1

  st.text_input(
      "その他（入力後 Enter キーまたは下のボタンで追加）",
      key=other_key,
      on_change=add_other_from_key,
  )
  if st.button("その他を追加", key="add_other_btn"):
    add_other_from_key()
    st.rerun()

  for i, fragment in enumerate(st.session_state.other_fragments):
    col1, col2 = st.columns([0.9, 0.1])
    col1.info(f"【その他】{fragment}")
    if col2.button("×", key=f"del_other_{i}"):
      st.session_state.other_fragments.pop(i)
      st.rerun()

  st.write("---")

  if st.button("文章を生成する", key="generate_btn"):
    all_reasons = ", ".join(
        [f"【理由】{r}" for r in st.session_state.reason_fragments]
    )
    all_others = ", ".join(
        [f"【その他】{o}" for o in st.session_state.other_fragments]
    )
    combined_fragments = f"{all_reasons}, {all_others}".strip(", ")
    st.session_state.combined_fragments_str = combined_fragments

    if st.session_state.mode == "メール":
      instructions = (
          "件名を含め、ビジネスメールの形式（宛名・挨拶・本文・結び）で作成してください。"
      )
    else:
      instructions = (
          "件名は不要です。チャットツールに適した、簡潔かつ相手との距離感に合わせたメッセージを作成してください。"
      )

    initial_prompt = f"""
        あなたはプロの文章構成アドバイザーです。以下の構造化された情報を元に文章を作成してください。
        
        ユーザーの立場: {current_role}
        送信手段: {st.session_state.mode}
        相手: {st.session_state.target}
        要件: {st.session_state.requirement}
        補足・詳細情報: {combined_fragments}
        
        指示: {instructions}
        """

    with st.spinner("Gemini APIで文章を生成中..."):
      generated_text = get_ai_response(initial_prompt)
      st.session_state.app_result_text = generated_text

    if not generated_text.startswith((
        "エラー:",
        "APIエラーが発生しました",
    )):
      input_summary = (
          f"[初回生成] 立場:{current_role} / 手段:{st.session_state.mode} / "
          f"相手:{st.session_state.target} / 要件:{st.session_state.requirement} / "
          f"補足:{combined_fragments}"
      )
      record_system_interaction(input_summary, generated_text)

    st.session_state.stage = "app_result"
    st.rerun()


# =========================================================
# 【条件A】システムあり：結果表示・文章修正フェーズ
# =========================================================
elif st.session_state.stage == "app_result":
  step_label = "【1/2】" if FIXED_ORDER == "app_first" else "【2/2】"
  st.subheader(f"{step_label} システムあり：生成結果の確認")

  st.markdown("#### 生成された文章")
  st.write(st.session_state.app_result_text)

  if st.session_state.app_revision_history:
    with st.expander("これまでの文章修正の履歴を見る"):
      for idx, rev in enumerate(st.session_state.app_revision_history, start=1):
        st.write(f"**修正 {idx} 回目の指示：** {rev['instruction']}")

  st.write("---")
  st.markdown("#### 📝 最終提出する連絡文（システムなし条件と同様の提出欄）")
  nonce = st.session_state.get("app_submit_area_nonce", 0)
  final_submit_key = f"app_final_submit_area_{nonce}"
  app_final_text = st.text_area(
      "最終的な連絡文を入力してください（生成文を参考にしながら、自分の名前や必要な箇所を補完・調整してください）",
      value="",
      height=220,
      key=final_submit_key,
      placeholder="ここに最終提出する連絡文を入力してください。",
  )

  if st.button(
      "✅ この結果で確定する（システムありの計測終了＆アンケートへ）",
      type="primary",
      key="app_finish_btn",
  ):
    if st.session_state.start_time is not None:
      elapsed = time.time() - st.session_state.start_time
      st.session_state.app_time_sec = round(elapsed, 1)
    st.session_state.app_submitted_text = app_final_text
    st.session_state.app_submit_area_nonce = (
        st.session_state.get("app_submit_area_nonce", 0) + 1
    )
    st.session_state.is_revising_app_text = False
    st.session_state.stage = "app_survey"
    st.rerun()

  st.write("")

  col1, col2 = st.columns(2)
  with col1:
    if st.button(
        "✏️ 入力内容を変更する（理由・その他など）",
        key="app_back_btn",
        use_container_width=True,
    ):
      st.session_state.is_revising_app_text = False
      st.session_state.stage = "app_input"
      st.rerun()

  with col2:
    if st.button(
        "🔄 文章を修正する（出力文への変更指示）",
        key="app_retry_btn",
        use_container_width=True,
    ):
      st.session_state.is_revising_app_text = True
      st.rerun()

  if st.session_state.is_revising_app_text:
    st.write("---")
    st.markdown("#### 🔄 生成された文章への修正指示")
    with st.form(key="app_revise_form", clear_on_submit=True):
      revision_instruction = st.text_area(
          "どのように修正したいですか？",
          height=90,
      )
      revise_submit = st.form_submit_button(
          "修正指示を反映して文章を再生成", type="primary"
      )

    if revise_submit:
      if revision_instruction.strip():
        revise_prompt = f"""
        あなたはプロの文章構成アドバイザーです。
        以下の「現在の生成文章」を、ユーザーの「修正指示」に従って修正してください。
        元の文脈（立場: {st.session_state.get("current_role", "")}、
        相手: {st.session_state.get("target", "")}、
        要件: {st.session_state.get("requirement", "")}）も踏まえて自然な文章にしてください。

        【現在の生成文章】
        {st.session_state.app_result_text}

        【修正指示】
        {revision_instruction}
        """
        with st.spinner("修正指示を反映して再生成中..."):
          updated_text = get_ai_response(revise_prompt)

        if not updated_text.startswith((
            "エラー:",
            "APIエラーが発生しました",
        )):
          record_system_interaction(
              f"[修正指示] {revision_instruction}", updated_text
          )

        st.session_state.app_revision_history.append({
            "instruction": revision_instruction,
            "result": updated_text,
        })
        st.session_state.app_result_text = updated_text
        st.session_state.is_revising_app_text = False
        st.rerun()
      else:
        st.warning("修正指示を入力してください。")


# =========================================================
# 【条件A】システムあり：アンケートフェーズ
# =========================================================
elif st.session_state.stage == "app_survey":
  step_label = "【1/2】" if FIXED_ORDER == "app_first" else "【2/2】"
  st.subheader(f"{step_label} システムあり条件：利用満足度アンケート")
  st.info(f"システムありでの作成時間: {st.session_state.app_time_sec} 秒")

  as1 = st.slider(
      "1. 文章を作る作業全体を通して、精神的な負担や疲れを感じましたか？"
      "（1: まったく感じなかった ～ 5: 非常に強く感じた）",
      1,
      5,
      3,
      key="as1",
  )
  as2 = st.slider(
      "2. 何をどの順番で書くか（構成）を考えるのに、頭を悩ませましたか？"
      "（1: まったく悩まなかった ～ 5: 非常に悩んだ）",
      1,
      5,
      3,
      key="as2",
  )
  as3 = st.slider(
      "3. 相手に合った敬語やマナー、表現を選ぶことに気を使いましたか？"
      "（1: まったく気を使わなかった ～ 5: 非常に気を使った）",
      1,
      5,
      3,
      key="as3",
  )
  as4 = st.slider(
      "4. 完成した文章の内容に満足していますか？"
      "（1: まったく満足していない ～ 5: 大変満足している）",
      1,
      5,
      3,
      key="as4",
  )
  as5 = st.slider(
      "5. 相手に送る連絡文として、自然さやマナーは適切でしたか？"
      "（1: 不適切 ～ 5: 大変適切）",
      1,
      5,
      3,
      key="as5",
  )
  as6 = st.slider(
      "6. 要素を分けて入力できるこのシステムは、文章作成の助けになりましたか？"
      "（1: まったく助けにならなかった ～ 5: 大変助けになった）",
      1,
      5,
      3,
      key="as6",
  )
  af = st.text_area(
      "7. 使ってみた感想、改善点などがあれば自由にお書きください。", key="af"
  )

  next_btn_label = (
      "アンケートを保存して次の条件（【2/2】システムなし）へ進む"
      if FIXED_ORDER == "app_first"
      else "アンケートを保存して実験を完了する"
  )

  if st.button(
      next_btn_label,
      type="primary",
      key="next_from_app_survey_btn",
  ):
    st.session_state.app_surveys = {
        "全体負担度": as1,
        "構成負担度": as2,
        "礼節負担度": as3,
        "成果物満足度": as4,
        "礼節満足度": as5,
        "システム満足度": as6,
        "自由記述": af,
    }

    if FIXED_ORDER == "app_first":
      st.session_state.stage = "control_ready"
    else:
      st.session_state.stage = "final_save"
    st.rerun()


# =========================================================
# 【条件B】システムなし：お題読み込み・開始待機フェーズ
# =========================================================
elif st.session_state.stage == "control_ready":
  step_label = "【1/2】" if FIXED_ORDER == "control_first" else "【2/2】"
  st.subheader(f"{step_label} 対照条件（システムなし条件）のお題確認")
  st.warning("⏳ まだ時間計測は始まっていません。")
  st.info(
      "下のボタンからお題画像を**別タブ**で開き、状況と目的をしっかり確認してください。\n\n"
      "お題を確認し、文章作成を始める準備が整ったら「文章作成を開始する」ボタンを押してください（押した瞬間から時間計測が始まります）。"
  )

  st.markdown("#### 🖼️ お題画像の確認")
  if CONTROL_TOPIC_IMAGE_URL:
    st.link_button(
        "🔗 お題画像を別タブで開く",
        url=CONTROL_TOPIC_IMAGE_URL,
        use_container_width=True,
        type="secondary",
    )
    st.caption(
        "※別タブでお題画像が開きます。確認が終わったらこのタブに戻って作成を開始してください。"
    )
  else:
    st.warning(
        f"お題画像URLが未設定です（`{active_pattern_id}` のシステムなし用）。"
        "コード上部の `RAW_IMAGE_URLS` にGitHubのRaw画像URLを設定してください。"
    )

  st.write("---")

  if st.button(
      "⏱️ お題を確認したので文章作成を開始する",
      type="primary",
      use_container_width=True,
  ):
    st.session_state.start_time = time.time()
    st.session_state.stage = "control_writing"
    st.rerun()


# =========================================================
# 【条件B】システムなし（自由記述・AI利用可条件）：文章作成フェーズ
# =========================================================
elif st.session_state.stage == "control_writing":
  step_label = "【1/2】" if FIXED_ORDER == "control_first" else "【2/2】"
  st.subheader(f"{step_label} 文章作成（システムなし条件）")
  st.info(
      "構造化されたフォームは使用できません。上部のAIチャットで相談しながら、下部の本文作成エリアに文章をまとめてください。"
  )

  if st.session_state.start_time is not None:
    current_elapsed = int(time.time() - st.session_state.start_time)
    st.success(
        f"⏱️ 計測中...（経過時間: {current_elapsed // 60} 分"
        f" {current_elapsed % 60} 秒）"
    )

  if CONTROL_TOPIC_IMAGE_URL:
    st.link_button(
        "🔗 お題画像を別タブで再確認する",
        url=CONTROL_TOPIC_IMAGE_URL,
    )

  # --- 1. 上部：AIに相談・質問するエリア ---
  st.write("### 🤖 AI相談・チャット欄")
  st.write("普段ブラウザ等でAIを使う感覚で質問ややり取りができます。")

  chat_container = st.container(height=300)
  with chat_container:
    if not st.session_state.get("control_chat_history"):
      st.info(
          "まだやり取りはありません。下の入力欄からAIに指示を送ってください。"
      )
    else:
      for chat in st.session_state.control_chat_history:
        with st.chat_message("user"):
          st.write(chat["prompt"])
        with st.chat_message("assistant"):
          st.write(chat["response"])

  with st.form(key="control_chat_form", clear_on_submit=True):
    user_input = st.text_area(
        "AIへの指示や相談内容を入力",
        height=80,
    )
    submit_btn = st.form_submit_button("AIに送信する", type="secondary")

  if submit_btn and user_input:
    if "control_chat_history" not in st.session_state:
      st.session_state.control_chat_history = []

    full_context = "これまでのやり取り:\n"
    for chat in st.session_state.control_chat_history:
      full_context += f"ユーザー: {chat['prompt']}\nAI: {chat['response']}\n"

    current_full_prompt = f"{full_context}\n今回の指示: {user_input}"

    with st.spinner("AIが回答を生成中..."):
      ai_res = get_ai_response(current_full_prompt)

    st.session_state.control_chat_history.append(
        {"prompt": user_input, "response": ai_res}
    )
    st.rerun()

  st.write("---")

  # --- 2. 下部：本文作成・編集エリア ---
  st.write("### 📝 本文作成エリア")
  control_result = st.text_area(
      "最終的な文章を直接入力・編集してください（AIの出力をコピー＆ペーストして調整することも可能です）",
      value=st.session_state.control_result_text,
      height=220,
      key="control_result_area",
  )
  st.session_state.control_result_text = control_result

  st.write("---")

  if st.button(
      "✅ システムなし文章作成を完了する",
      type="primary",
      key="control_done_btn",
  ):
    if st.session_state.start_time is not None:
      elapsed = time.time() - st.session_state.start_time
      st.session_state.control_time_sec = round(elapsed, 1)
    st.session_state.control_result_text = control_result
    st.session_state.stage = "control_survey"
    st.rerun()


# =========================================================
# 【条件B】システムなし：アンケートフェーズ
# =========================================================
elif st.session_state.stage == "control_survey":
  step_label = "【1/2】" if FIXED_ORDER == "control_first" else "【2/2】"
  st.subheader(f"{step_label} システムなし条件：利用満足度アンケート")
  st.info(f"システムなしでの作成時間: {st.session_state.control_time_sec} 秒")

  cs1 = st.slider(
      "1. 文章を作る作業全体を通して、精神的な負担や疲れを感じましたか？"
      "（1: まったく感じなかった ～ 5: 非常に強く感じた）",
      1,
      5,
      3,
      key="cs1",
  )
  cs2 = st.slider(
      "2. 何をどの順番で書くか（構成）を考えるのに、頭を悩ませましたか？"
      "（1: まったく悩まなかった ～ 5: 非常に悩んだ）",
      1,
      5,
      3,
      key="cs2",
  )
  cs3 = st.slider(
      "3. 相手に合った敬語やマナー、表現を選ぶことに気を使いましたか？"
      "（1: まったく気を使わなかった ～ 5: 非常に気を使った）",
      1,
      5,
      3,
      key="cs3",
  )
  cs4 = st.slider(
      "4. 完成した文章の内容に満足していますか？"
      "（1: まったく満足していない ～ 5: 大変満足している）",
      1,
      5,
      3,
      key="cs4",
  )
  cs5 = st.slider(
      "5. 相手に送る連絡文として、自然さやマナーは適切でしたか？"
      "（1: 不適切 ～ 5: 大変適切）",
      1,
      5,
      3,
      key="cs5",
  )
  cs6 = st.slider(
      "6. この環境（上部のAIチャットと本文作成欄）は、文章作成の助けになりましたか？"
      "（1: まったく助けにならなかった ～ 5: 大変助けになった）",
      1,
      5,
      3,
      key="cs6",
  )
  ai_usage_control = st.radio(
      "7. 【追加質問】この条件（システムなし/自由記述・AIチャット）において、AIをどのように利用しましたか？",
      options=[1, 2, 3, 4],
      format_func=lambda x: {
          1: "1: AIをまったく使用しなかった（完全自力）",
          2: "2: 少し使用した（表現の確認程度）",
          3: "3: 下書きやたたき台を作らせ、自分で修正して仕上げた",
          4: "4: ほぼ全文をAIに作成させ、微調整だけ行った",
      }[x],
      key="ai_usage_control_radio",
  )
  cf = st.text_area(
      "8. 使ってみた感想、改善点などがあれば自由にお書きください。", key="cf"
  )

  next_btn_label = (
      "アンケートを保存して次の条件（【2/2】システムあり）へ進む"
      if FIXED_ORDER == "control_first"
      else "アンケートを保存して実験を完了する"
  )

  if st.button(
      next_btn_label,
      type="primary",
      key="next_from_control_survey_btn",
  ):
    st.session_state.control_surveys = {
        "全体負担度": cs1,
        "構成負担度": cs2,
        "礼節負担度": cs3,
        "成果物満足度": cs4,
        "礼節満足度": cs5,
        "システム満足度": cs6,
        "AI利用度_システムなし": ai_usage_control,
        "自由記述": cf,
    }

    if FIXED_ORDER == "control_first":
      st.session_state.stage = "app_ready"
    else:
      st.session_state.stage = "final_save"
    st.rerun()


# =========================================================
# 最終ステップ：データ作成・CSVダウンロード ＆ 完了画面
# =========================================================
elif st.session_state.stage == "final_save":
  st.subheader("まだ終わっていません")
  st.success(
      "まだ終わっていません、以下の手順で結果CSVをダウンロードして提出してください。"
  )

  if not st.session_state.get("data_already_saved", False):
    app_s = st.session_state.get("app_surveys", {})
    con_s = st.session_state.get("control_surveys", {})

    chat_logs = st.session_state.get("control_chat_history", [])
    formatted_prompts = "\n---\n".join([
        f"[{i+1}回目] 指示: {c['prompt']} / 応答: {c['response']}"
        for i, c in enumerate(chat_logs)
    ])
    sys_logs = st.session_state.get("sys_chat_history", [])
    formatted_sys_logs = "\n---\n".join([
        f"[{c['turn']}回目] 入力/指示: {c['user']} / 応答: {c['assistant']}"
        for c in sys_logs
    ])

    participant_id_val = st.session_state.get(
        "participant_id", get_default_participant_id()
    )
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    file_ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    new_data = {
        "被験者ID": [participant_id_val],
        "日時": [now_str],
        "パターンID": [st.session_state.pattern_id],
        "パターン名": [PATTERN_NAME],
        "実施順序": [st.session_state.experiment_order],
        "システムあり_お題URL": [APP_TOPIC_IMAGE_URL],
        "システムなし_お題URL": [CONTROL_TOPIC_IMAGE_URL],
        "日常AI利用度": [st.session_state.get("ai_habit", 3)],
        "ユーザーの立場": [st.session_state.get("current_role", "")],
        "送信手段": [st.session_state.get("mode", "")],
        "相手": [st.session_state.get("target", "")],
        "要件": [st.session_state.get("requirement", "")],
        "補足タグ": [st.session_state.get("combined_fragments_str", "")],
        # 【システムありデータ】
        "システムあり_時間_秒": [st.session_state.get("app_time_sec", 0)],
        "システムあり_やり取り回数": [st.session_state.get("sys_turn_count", len(sys_logs))],
        "システムあり_チャット履歴": [formatted_sys_logs],
        "システムあり_生成文章": [st.session_state.get("app_result_text", "")],
        "システムあり_最終提出文章": [st.session_state.get("app_submitted_text", "")],
        "システムあり_全体負担度": [app_s.get("全体負担度", 0)],
        "システムあり_構成負担度": [app_s.get("構成負担度", 0)],
        "システムあり_礼節負担度": [app_s.get("礼節負担度", 0)],
        "システムあり_成果物満足度": [app_s.get("成果物満足度", 0)],
        "システムあり_礼節満足度": [app_s.get("礼節満足度", 0)],
        "システムあり_システム満足度": [app_s.get("システム満足度", 0)],
        "システムあり_自由記述": [app_s.get("自由記述", "")],
        # 【システムなし（自由記述・AIチャット）データ】
        "システムなし_時間_秒": [st.session_state.get("control_time_sec", 0)],
        "システムなし_チャット往復数": [len(chat_logs)],
        "システムなし_入力プロンプト": [formatted_prompts],
        "システムなし_作成文章": [st.session_state.get("control_result_text", "")],
        "システムなし_全体負担度": [con_s.get("全体負担度", 0)],
        "システムなし_構成負担度": [con_s.get("構成負担度", 0)],
        "システムなし_礼節負担度": [con_s.get("礼節負担度", 0)],
        "システムなし_成果物満足度": [con_s.get("成果物満足度", 0)],
        "システムなし_礼節満足度": [con_s.get("礼節満足度", 0)],
        "システムなし_システム満足度": [con_s.get("システム満足度", 0)],
        "システムなし_AI利用度": [con_s.get("AI利用度_システムなし", 1)],
        "システムなし_自由記述": [con_s.get("自由記述", "")],
    }

    df_new = pd.DataFrame(new_data)

    # 被験者ごとの個別CSVデータ（メモリ上に保持）
    csv_buf = io.StringIO()
    df_new.to_csv(
        csv_buf, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_ALL
    )
    st.session_state.result_csv_bytes = csv_buf.getvalue().encode("utf-8-sig")
    safe_id = "".join(
        c if c.isalnum() or c in ("_", "-") else "_" for c in participant_id_val
    )
    st.session_state.result_csv_filename = f"experiment_{safe_id}_{file_ts}.csv"

    # サーバー側にも参考として保存
    csv_file = "experiment_results.csv"
    if not os.path.exists(csv_file):
      df_new.to_csv(
          csv_file, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_ALL
      )
    else:
      df_new.to_csv(
          csv_file,
          mode="a",
          header=False,
          index=False,
          encoding="utf-8-sig",
          quoting=csv.QUOTE_ALL,
      )

    st.session_state.data_already_saved = True

  st.write("---")
  col1, col2 = st.columns(2)
  with col1:
    st.metric(
        "⏱️ システムあり作成時間",
        f"{st.session_state.get('app_time_sec', 0)} 秒",
    )
  with col2:
    st.metric(
        "⏱️ システムなし作成時間",
        f"{st.session_state.get('control_time_sec', 0)} 秒",
    )

  st.write("---")
  st.markdown("#### 1. 結果CSVファイルのダウンロード")
  if st.session_state.get("result_csv_bytes"):
    st.download_button(
        label="📥 実験結果CSVをダウンロードする",
        data=st.session_state.result_csv_bytes,
        file_name=st.session_state.result_csv_filename or "experiment_result.csv",
        mime="text/csv",
        type="primary",
        use_container_width=True,
        key="final_result_csv_download",
    )
  else:
    st.warning("CSVデータの生成が完了していません。")

  st.write("---")
  st.markdown("#### 2. Googleフォームからの提出")
  if GOOGLE_FORM_URL:
    st.link_button(
        "🔗 Googleフォームを開いてCSVを提出する",
        url=GOOGLE_FORM_URL,
        use_container_width=True,
    )
  else:
    st.info(
        "GoogleフォームのURLが未設定です。コード上部の `GOOGLE_FORM_URL` にフォームのURLを設定してください。"
    )

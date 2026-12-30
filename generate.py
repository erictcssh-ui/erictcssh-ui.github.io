#!/usr/bin/env python3
"""從臉書粉專匯出檔（fb-export/）產生網站文章頁。

用法：python3 generate.py
輸入：../fb-export/this_profile's_activity_across_facebook/posts/profile_posts_1.json
輸出：articles/*.html（含 cat-*/tag-* 專頁）、index.html、sitemap.xml、robots.txt、
      feed.xml、404.html、images/posts/（複製時自動壓縮至最長邊 1600px）
"""
import hashlib
import json
import html
import re
import shutil
import datetime
from pathlib import Path

from PIL import Image, ImageOps

SITE = Path(__file__).parent
# 靜態頁／指南頁的 lastmod 快取（內容雜湊 → 日期），供 sitemap 使用
LASTMOD_CACHE = SITE / ".lastmod.json"
EXPORT = SITE.parent / "fb-export"
POSTS_JSON = EXPORT / "this_profile's_activity_across_facebook/posts/profile_posts_1.json"
MEDIA_OUT = SITE / "images/posts"
ARTICLES = SITE / "articles"

SITE_URL = "https://tcmdrerichuang.com"
SITE_TITLE = "中醫師 黃彥鈞"
SUBTITLE = "中醫徒手・內針傷整合・精準全人醫療"
COPYRIGHT = "© 2026 中醫師 黃彥鈞・本站內容為衛教知識分享，不能取代實際診療"
COVER = "images/cover.jpg"
LINE_URL = "https://lin.ee/9DUnnrf"
GA_ID = "G-X33M4KHKF0"  # Google Analytics 4
GA_SNIPPET = f"""<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', '{GA_ID}');
  </script>"""
FB_URL = "https://www.facebook.com/profile.php?id=100078069915625"
IG_URL = "https://www.instagram.com/tcmdrerichuang"

# CSS 版本號：內容一變網址就變，訪客瀏覽器立即抓新版（避免快取舊樣式）
CSS_V = hashlib.md5((SITE / "css/style.css").read_bytes()).hexdigest()[:8]

MAX_IMG_EDGE = 1600     # 圖片壓縮：最長邊
JPEG_QUALITY = "80"
COMPRESS_MIN_BYTES = 200_000  # 小於此大小不重壓

# 時效性門診公告（停診、時段異動）：不留存（2026-07-17 醫師指示）
ANNOUNCE_WORDS = ["停診", "休診", "門診時間異動", "門診異動", "看診時間調整", "診所公告"]

CATEGORIES = [
    ("醫案分享", ["診間", "患者", "病人", "個案", "來診", "主訴", "治療後", "復診", "初診"]),
    ("教學與工作坊", ["工作坊", "講師", "助教", "學員", "授課", "教學", "梯次", "開課"]),
    ("進修筆記", ["進修", "上課", "課程", "筆記", "研習", "研討",
                  "Module", "SCS", "PRT", "CounterStrain", "Scar work", "PAK"]),
    ("衛教碎碎念", ["衛教", "保養", "建議", "日常", "飲食", "睡眠", "中暑", "養生", "預防", "注意"]),
]
FALLBACK_CATEGORY = "隨筆"

# 標籤四維度：部位（區域）／症狀（主訴）／療法／主題
TAG_GROUPS = [
    ("部位", {
        "肩頸": ["肩頸", "頸椎", "脖子", "肩膀"],
        "下背・腰": ["下背", "腰痛", "腰椎", "閃到腰"],
        "骨盆": ["骨盆"],
        "薦髂關節": ["薦髂"],
        "尾椎": ["尾椎", "尾骨", "尾骶"],
        "膝蓋": ["膝蓋", "膝痛", "膝關節"],
        "髖・腹股溝": ["髖關節", "髖部", "腹股溝", "鼠蹊"],
        "手肘・手腕": ["網球肘", "高爾夫球肘", "媽媽手", "手腕", "手肘", "板機指"],
        "足・踝": ["足底筋膜", "腳踝", "足弓", "足跟", "拇趾"],
        "顳顎關節": ["顳顎"],
    }),
    ("症狀", {
        "落枕": ["落枕"],
        "頭痛・偏頭痛": ["頭痛", "偏頭痛"],
        "暈眩": ["暈眩", "頭暈", "眩暈"],
        "耳鳴・耳悶": ["耳鳴", "耳悶", "腦鳴"],
        "失眠": ["失眠"],
        "睡眠呼吸中止": ["呼吸中止", "OSA"],
        "經痛・月經": ["經痛", "月經"],
        "產後・孕期": ["產後", "孕婦", "懷孕", "哺乳"],
        "腸胃・胃食道逆流": ["胃食道逆流", "脹氣", "腸胃", "胃痛", "便秘"],
        "鼻炎・過敏": ["鼻炎", "鼻塞", "過敏"],
        "皮膚": ["皮膚癢", "蕁麻疹", "濕疹"],
    }),
    ("療法", {
        "乾針／超音波針刀": ["乾針", "針刀"],
        "徒手治療": ["徒手"],
        "疤痕鬆解": ["疤痕"],
        "顱頸整合": ["顱頸", "顱初"],
        "美顏針": ["美顏針", "F.A.C.E"],
        "中藥調理": ["中藥", "方藥", "湯藥", "科學中藥", "水藥"],
    }),
    ("主題", {
        "表面解剖": ["表面解剖"],
        "經典・內經": ["黃帝內經", "內經", "傷寒論", "經方"],
    }),
]
TAGS = {name: words for _, group in TAG_GROUPS for name, words in group.items()}
MAX_TAGS = 4  # 每篇最多標籤數（部位＋症狀＋療法可共存）

# 人工核定標籤（2026-07-21 逐篇審核）：優先於自動關鍵字規則；空列表＝不掛任何標籤
TAG_OVERRIDES = {
    "post-2026-10-28": ["乾針／超音波針刀"],                                  # 疼痛疊加層次（HIVD）
    "post-2026-12-31": [],   # 2026 年度回顧（不掛部位／療法標籤）
    "post-2026-12-15": ["乾針／超音波針刀", "徒手治療", "肩頸"],              # AI agent 找到診間（外國患者／DGSA 名錄）
    "post-2026-12-12": ["乾針／超音波針刀", "徒手治療", "顳顎關節", "肩頸"],   # 顏面張力（補乾針）
    "post-2026-10-24": ["乾針／超音波針刀", "徒手治療"],                      # 薦髂醫案：三股結
    "post-2026-10-17": ["乾針／超音波針刀", "徒手治療"],              # 休息不等於修復：衛教觀念文
    "post-2026-08-16": ["耳鳴・耳悶", "顱頸整合", "徒手治療"],  # 耳咽管開放症：口腔內＋高位頸椎＋顳骨三方向
    "post-2026-06-18": ["肩頸", "乾針／超音波針刀"],            # 顏面抽動案，耳鳴僅開頭回顧
    "post-2026-04-20": ["下背・腰", "乾針／超音波針刀"],        # 假性坐骨神經痛，誤標經痛
    "post-2026-01-15": ["下背・腰"],                            # 拉筋衛教講腰，誤標膝蓋
    "post-2024-03-10": ["顱頸整合", "徒手治療"],                # 大小臉/顱骨調整，失眠僅一句帶過
    "post-2025-12-17": ["肩頸", "腸胃・胃食道逆流"],            # 系統觀文，未引內經
    "post-2026-03-05": ["徒手治療"],                            # 以柔克剛，未引經典
    "post-2025-02-09": [],                                      # 中藥課程短貼文，無臨床內容
    "post-2024-07-20": ["顱頸整合"],                            # 複視/顱骨校正案，暈眩僅次要
    "post-2024-01-29": [],                                      # 新醫師加入公告
    "post-2024-10-15-2": ["肩頸", "耳鳴・耳悶", "乾針／超音波針刀", "徒手治療"],  # 多醫案合輯（醫師核可保留耳鳴）
    "post-2026-01-21": ["肩頸", "徒手治療", "乾針／超音波針刀"],  # 肩膀表現升級，誤標骨盆
    "post-2025-03-19": ["肩頸", "徒手治療"],                    # 手麻/肩胛案
    "post-2024-11-05": ["骨盆", "腸胃・胃食道逆流", "徒手治療"],  # 排便困擾因骨盆，補腸胃
    "post-2024-05-24": ["暈眩", "肩頸"],                        # 枕下肌群/眩暈，補肩頸
    "post-2023-05-23": ["顱頸整合", "頭痛・偏頭痛"],            # 顱骨/臉對稱案
    "post-2026-02-07": ["手肘・手腕", "產後・孕期"],            # 媽媽手，肩頸僅帶過
    # ── 2026-07-23 全站標籤總稽核：部位/症狀標籤限臨床內容，課程筆記不掛部位標 ──
    "post-2023-08-13": [],                                      # Gibbons骨盆課心得，移除下背/骨盆
    "post-2025-03-01": [],                                      # Neumann髖課Day1短文
    "post-2025-03-02": [],                                      # Neumann髖課重點筆記，非臨床
    "post-2025-11-25": [],                                      # PNF骨盆工作坊課程
    "post-2024-05-08": ["徒手治療"],                            # 讀書會骨盆評估分享，移除骨盆部位標
    "post-2025-04-28": ["乾針／超音波針刀"],                    # DN Advanced乾針課，誤掛徒手
    "post-2024-10-24": ["產後・孕期", "徒手治療"],              # 產後媽媽觀念文，肩頸僅帶過
    "post-2026-07-22": ["髖・腹股溝", "骨盆", "徒手治療", "乾針／超音波針刀"],  # 髖夾擠診療紀錄（醫師核定補療法標）
    "post-2026-07-23": ["薦髂關節", "骨盆", "乾針／超音波針刀", "徒手治療"],    # 薦髂沾黏針刀案，補核心部位標
    "post-2026-07-26": ["顳顎關節", "乾針／超音波針刀", "表面解剖"],            # 乾針工作坊助教＋TMJ即席案（醫師核定）
}

# 人工核定分類（2026-07-21 隨筆81篇逐篇審核）：優先於自動關鍵字規則
CATEGORY_OVERRIDES = {
    "post-2026-07-26": "教學與工作坊",   # 乾針工作坊助教記事（2026-07-26 原生新文）
    "post-2026-08-06": "進修筆記",       # 傅士豪 MET 課後臨床應用（自動分類誤判為教學與工作坊）
    "post-2026-10-28": "醫案分享",       # 疼痛疊加層次（防誤判）
    "post-2026-12-31": "隨筆",           # 2026 年度回顧
    "post-2026-12-15": "隨筆",           # AI agent 找到診間（診間故事）
    "post-2026-12-12": "醫案分享",       # 顏面張力（眼瞼／TMJ）
    "post-2026-10-24": "醫案分享",       # 薦髂關節求醫迷航（防誤判）
    "post-2026-10-17": "衛教碎碎念",     # 休息不等於修復（衛教觀念文，先掛覆寫防誤判）
    "post-2026-08-09": "進修筆記",       # DGSA 乾針治療師認證三年歷程（自動分類誤判為醫案分享）
    # → 醫案分享
    "post-2023-07-02": "醫案分享",       # 27歲媽媽治療後回饋
    "post-2024-04-25": "醫案分享",       # 但頭汗出：傷寒論＋斜方肌，東門聯合門診案
    "post-2024-10-15": "醫案分享",       # T3肋與胸骨柄交接處徒手調整
    "post-2024-10-26": "醫案分享",       # 治療老友母親多年疼痛＋傷寒論序感悟
    "post-2024-12-19-2": "醫案分享",     # 尾椎痛不調尾椎：產後薦髂失能案
    "post-2025-02-24-2": "醫案分享",     # 疤痕出奇蛋：剖腹產疤痕抑制核心案
    "post-2025-03-06": "醫案分享",       # 產後臉浮腫：肩頸筋膜與體液循環案
    "post-2025-11-07": "醫案分享",       # Scarwork 處理20年疤痕改善食指關節痛
    # → 進修筆記
    "post-2022-05-09": "進修筆記",       # 《傷寒解惑論述議》讀書心得
    "post-2023-08-12": "進修筆記",       # 腰椎骨盆薦椎課 Day2
    "post-2023-08-12-2": "進修筆記",     # 同課程請大師簽名
    "post-2024-03-16": "進修筆記",       # Neumann 肩關節書到貨
    "post-2024-11-19": "進修筆記",       # 中國古典針灸學大綱研讀
    "post-2024-12-02": "進修筆記",       # MET 祖師新書研讀
    "post-2025-03-01": "進修筆記",       # Neumann 髖關節課 Day1
    "post-2025-03-02": "進修筆記",       # Neumann 髖關節課重點筆記
    "post-2025-03-09": "進修筆記",       # 傅士豪肌動學讀書會
    "post-2025-03-28": "進修筆記",       # 瑞士 DGSA 徒手/乾針認證取得
    "post-2025-04-28-2": "進修筆記",     # 課程 Day3 花絮
    "post-2025-08-23": "進修筆記",       # OpenEvidence 實證文獻工具
    "post-2025-09-07-2": "進修筆記",     # 肌筋膜脈學讀書會33週完成
    "post-2025-09-28": "進修筆記",       # 中西醫整合讀書會開跑
    "post-2025-10-01": "進修筆記",       # 超音波新書
    "post-2025-10-05": "進修筆記",       # 中西醫整合討論會 case report 報告
    "post-2026-02-23": "進修筆記",       # 進階頸椎課程
    "post-2026-03-26": "進修筆記",       # Cranial Osteopathy 四日課
    "post-2026-04-24": "進修筆記",       # 布拉格內臟鬆動術報名
    "post-2026-05-03": "進修筆記",       # 內臟鬆弛術＋KUB判讀讀書會
    # → 教學與工作坊
    "post-2023-06-03": "教學與工作坊",   # 230618 徒手/骨傷分享會
    "post-2023-11-11": "教學與工作坊",   # 初玩傷科第一堂（仁愛學弟妹）
    "post-2024-06-07": "教學與工作坊",   # 主辦入門望診課（蔡易憲院長授課）
    "post-2025-12-29": "教學與工作坊",   # 取得臨床醫學指導教師資格
    "post-2026-03-18": "教學與工作坊",   # 返校園授課前導（素問引文）
    "post-2026-03-22": "教學與工作坊",   # 首訪長庚校園（授課行）
    # → 中醫衛教
    "post-2023-08-22": "衛教碎碎念",       # 整脊屬醫療行為之安全宣導
    "post-2024-03-23": "衛教碎碎念",       # 顱初結構還原：顱骨系統衛教長文
    "post-2025-05-07": "衛教碎碎念",       # 「喀」之前先排除風險之安全宣導
    # ── 2026-07-23 衛教分類複審：敘事主體為個案者歸醫案 ──
    "post-2025-06-12": "醫案分享",       # 突發性暈眩體能訓練師案
    "post-2024-07-27": "醫案分享",       # 兩年下背痛骨盆校正案
    "post-2023-08-17": "醫案分享",       # 膝蓋ACL斷裂轉診案
    "post-2024-12-12": "醫案分享",       # OSA跨科協作案
    "post-2025-07-09": "醫案分享",       # 助理右上腹痛徒手處理案
    # ── 網站原生新文章 ──
    "post-2026-07-22": "衛教碎碎念",       # 髖關節夾擠與發炎衛教（首篇原生文章）
    # ── 2026-07-21 醫案/衛教全量複審（醫師核可）：關鍵字誤入醫案/衛教者歸位 ──
    "post-2023-05-09": "醫案分享",       # 國中生步態分析案（原誤入衛教）
    "post-2024-08-15": "衛教碎碎念",       # 「治療＋訓練」理念衛教（原誤入醫案）
    "post-2023-09-06": "進修筆記",       # 肌筋膜脈學學習心得
    "post-2024-06-13-2": "進修筆記",     # TMD 讀書小記
    "post-2025-06-22": "進修筆記",       # 居家醫療聯合訓練課程
    "post-2025-10-02": "進修筆記",       # 讀書會與整合討論會報告準備
    "post-2025-10-29": "進修筆記",       # 解剖營「回到原則」共鳴
    "post-2026-03-27": "進修筆記",       # 顱骨骨病學工作坊心得
    "post-2023-10-31-2": "教學與工作坊", # 分享會輸出「教學相長」感悟
    "post-2024-05-08": "教學與工作坊",   # 讀書會骨盆評估方法分享（講者）
    "post-2025-05-18": "教學與工作坊",   # 一日工作坊紀錄
    "post-2025-07-03": "教學與工作坊",   # 工作坊學員回饋感言
    "post-2022-02-08": "隨筆",           # 部落格開張自述
    "post-2023-10-31": "隨筆",           # 萬聖節趣事
    "post-2024-09-05": "隨筆",           # 診所擴大布置
    "post-2025-01-01": "隨筆",           # 新年插畫與女兒
    "post-2025-04-06": "隨筆",           # 「人體結構的手工藝師」職人感悟
    "post-2025-08-26": "隨筆",           # 「師」字輩感悟
    "post-2025-09-27": "隨筆",           # 老朋友辭職返台的故事
    "post-2025-10-06": "隨筆",           # 中秋節祝賀
    "post-2025-11-11": "隨筆",           # 外國患者取消約診趣事
    "post-2026-02-22": "隨筆",           # 年假結束育兒感想
    "post-2026-07-08-2": "隨筆",         # 大學老友十年重逢
}

# 人工核定標題（2026-07-21 醫師核可）：取代自動「取內文首行」，
# 供搜尋結果與列表呈現主題；未列者維持自動標題。內文不動。
TITLE_OVERRIDES = {
    "post-2023-05-09": "走路半墊半跳的國中生：一次步態觀察與分析",
    "post-2023-07-02": "治療後的好消息：一位年輕媽媽的回饋",
    "post-2023-08-17": "膝蓋「趴」一聲之後：前十字韌帶斷裂的轉診紀錄",
    "post-2023-08-22": "「整脊」屬於醫療行為：安全就醫的提醒",
    "post-2023-09-02": "十五歲女孩尾椎痛一年：尾椎偏移的調整紀錄",
    "post-2024-03-11": "喉嚨卡卡，處理的卻是二腹肌：舌骨肌群診間小記",
    "post-2024-03-23": "頭顱骨可以「調」嗎？認識顱縫活動與顱骨系統失衡",
    "post-2024-04-14": "六、七年的耳鳴耳悶：從顱骨結構切入的治療紀錄",
    "post-2024-04-25": "十餘年的「但頭汗出」：傷寒論條文與斜方肌功能的交會",
    "post-2024-07-09": "高音頻耳鳴與耳悶：肌筋膜評估帶來的意外收穫",
    "post-2024-07-27": "兩年下背痛：薦髂關節與骨盆的徒手校正紀錄",
    "post-2024-07-31": "調骨盆，到底在調什麼？談骨盆的「回正能力」",
    "post-2024-08-20": "「終於有醫生聽得懂我在說什麼」：肌筋膜疼痛與中樞敏感化",
    "post-2024-08-27": "中風後遺症的緩步進展：內科、針灸與徒手並用的紀錄",
    "post-2024-08-30": "跑者的右脅肋痛：從腹直肌與髂腰肌找到源頭",
    "post-2024-09-19": "骨盆的自我回正能力有多重要？兩位個案的紀錄",
    "post-2024-10-15-2": "診間紀錄四則：背闊肌與胸廓呼吸的變化",
    "post-2024-10-24": "「原來中醫也處理痠痛？」談現代中醫傷科與徒手治療",
    "post-2024-10-26": "上以療君親之疾：為老友母親處理多年疼痛的感悟",
    "post-2024-12-12": "二十多年睡不好，原來與睡眠呼吸中止有關：一次跨科協作",
    "post-2024-12-19-2": "尾椎痛，不一定調尾椎：一位產後媽媽的薦髂關節失能紀錄",
    "post-2025-02-20": "兩年無法躺睡的耳朵深處痛：胸鎖乳突肌的關鍵角色",
    "post-2025-02-24-2": "臀腿痛數月不癒，關鍵在剖腹產疤痕：疤痕鬆解與核心恢復",
    "post-2025-03-06": "產後單側臉浮腫：從僵硬肩頸找回臉部循環",
    "post-2025-03-19": "手麻六年，未必是頸椎壓迫：肌筋膜失能的另一種可能",
    "post-2025-05-02": "產後四個月恥骨痛：恥骨聯合錯位與骨盆校正",
    "post-2025-05-07": "「喀」之前，先排除風險：談整脊的安全前提",
    "post-2025-05-14": "長年頭痛，原來可以看中醫傷科",
    "post-2025-06-12": "突發性暈眩，又見胸鎖乳突肌：一位體能訓練師的診療紀錄",
    "post-2025-07-10": "長年「尾椎痛」，痛的其實是薦椎：骨盆評估的重要性",
    "post-2025-11-07": "二十年的舊疤痕，輕柔手法後的變化：疤痕處理與手指關節痛",
}

# 人工核定摘要（2026-07-22）：精選醫案的列表摘要／meta 描述／RSS 摘要，
# 取代自動「取內文前80字」的 FB 口吻開頭；內文不動。
EXCERPT_OVERRIDES = {
    "post-2026-07-26": "工作坊尾聲的意外插曲：5 分鐘、2 針，學員多年的顳顎關節卡卡瞬間順暢。看似戲劇性的變化背後沒有魔術——是解剖學、肌動學與生物力學的扎實地基。",
    "post-2024-12-19-2": "產後一個月的媽媽尾椎痛到坐不住，觸診發現尾椎本身並無異狀——問題出在薦髂關節與腰薦結構的失能，徒手與針灸並用的診療紀錄。",
    "post-2025-02-24-2": "臀腿痛數月、連坐著都困難，評估發現剖腹產疤痕抑制了核心肌群的發力；鬆解疤痕後，連脹氣困擾也一併改善的一次紀錄。",
    "post-2025-03-06": "產後單側臉浮腫、右眼瞼略下垂，源頭在僵硬肩頸限制了顱頸連動與體液循環；徒手鬆解後臉部消腫的過程紀錄。",
    "post-2026-01-17": "檢查都正常，卻反覆頭痛、暈眩、耳鳴？認識脖子前側的胸鎖乳突肌（SCM）——轉移痛的「偽裝大師」，以及精準、安全處理它的方式。",
    "post-2025-03-19": "手麻六年、麻到影響睡眠，卻不是頸椎壓迫；從肩胛與下背肌群的失能找到源頭，標本並治的診療思路。",
    "post-2025-05-14": "每週發作的長年頭痛，內科調理始終無法斷根；從高位頸椎與相關肌群切入處理後，兩週未再發作的變化紀錄。",
    "post-2024-12-12": "睡不好二十多年、身心俱疲，問診與脈象指向睡眠呼吸中止；重新檢測並調整呼吸器參數後終於一夜好眠的跨科協作紀錄。",
    "post-2024-04-14": "從懷孕開始、持續六七年的耳鳴耳悶，各處求醫未果；從顱骨排列與顳骨結構切入治療的過程與患者回饋。",
}

# 首頁精選醫案（2026-07-21 醫師核可）：呈現診療風格的代表性紀錄
FEATURED_POSTS = [
    "post-2024-12-19-2",   # 尾椎痛不調尾椎（產後薦髂）
    "post-2025-02-24-2",   # 剖腹產疤痕與臀腿痛
    "post-2025-03-06",     # 產後單側臉浮腫
    "post-2026-01-17",     # 頭痛暈眩檢查正常：SCM「偽裝大師」衛教＋案例
    "post-2025-03-19",     # 手麻六年
    "post-2025-05-14",     # 長年頭痛看中醫傷科
    "post-2024-12-12",     # 睡眠呼吸中止跨科協作
    "post-2024-04-14",     # 耳鳴六七年（顱骨結構）
]

# 副分類（2026-07-23）：文章同時屬於第二分類——會列入該分類頁、文章頁顯示雙膠囊；
# 麵包屑、列表卡片與統計仍以主分類為準
EXTRA_CATEGORIES = {
    "post-2026-07-22": ["醫案分享"],   # 髖夾擠：衛教框架＋診療紀錄（醫師核定雙分類）
}

# 過期時效性公告／漏網轉發，人工列管移除（依 2026-07-17 過濾原則；自動規則未攔到）
EXCLUDE_POSTS = {
    "post-2023-03-04",   # 2023.03 月門診表
    "post-2026-02-13",   # 農曆年前最後看診日公告
    "post-2026-03-16",   # 週六門診地點異動公告（已生效，現行資訊在門診頁）
    "post-2025-08-22",   # 轉發他人貼文評「有效才收錢」（2026-07-21 醫師指示刪）
    "post-2024-01-29",   # 新醫師加入公告（時效已過，2026-07-26 醫師指示刪）
    "post-2024-05-16",   # 問卷填寫呼籲（時效已過，2026-07-26 醫師指示刪）
}

# 文章 → 疼痛指南 的內部連結對照（2026-07-30 建立）
# 主連結一個、次要最多一個；渲染在文章頁「延伸閱讀」上方。新增文章時在此加一行即可。
ARTICLE_GUIDES = {
    "post-2026-08-16": ["ear-fullness.html", "tinnitus.html"],
    "post-2023-05-23": ["headache.html"],
    "post-2023-08-17": ["knee-pain.html"],
    "post-2023-09-02": ["coccydynia.html"],
    "post-2024-03-10": ["neck-pain.html", "headache.html"],
    "post-2024-03-12": ["tmj-disorder.html", "tinnitus.html"],
    "post-2024-03-14": ["neck-pain.html"],
    "post-2024-03-23": ["tmj-disorder.html"],
    "post-2024-04-14": ["tinnitus.html"],
    "post-2024-05-24": ["dizziness.html", "neck-pain.html"],
    "post-2024-07-09": ["tinnitus.html"],
    "post-2024-07-27": ["si-joint-dysfunction.html", "low-back-pain.html"],
    "post-2026-10-01": ["low-back-pain.html"],
    "post-2024-08-20": ["si-joint-dysfunction.html"],
    "post-2024-09-12": ["neck-pain.html", "interscapular-pain.html"],
    "post-2024-09-19": ["coccydynia.html", "si-joint-dysfunction.html"],
    "post-2024-10-15-2": ["tinnitus.html"],
    "post-2024-12-19-2": ["coccydynia.html", "si-joint-dysfunction.html"],
    "post-2025-02-20": ["neck-pain.html", "tinnitus.html"],
    "post-2025-03-06": ["neck-pain.html"],
    "post-2025-03-19": ["neck-pain.html", "hand-numbness.html"],
    "post-2025-05-14": ["headache.html", "shoulder-pain.html"],
    "post-2025-06-12": ["dizziness.html", "neck-pain.html"],
    "post-2025-07-10": ["coccydynia.html"],
    "post-2025-11-27": ["si-joint-dysfunction.html", "plantar-fasciitis.html"],
    "post-2025-11-29": ["manual-therapy.html", "si-joint-dysfunction.html"],
    "post-2025-12-10": ["neck-pain.html", "leg-length-discrepancy.html"],
    "post-2025-12-11": ["tmj-disorder.html", "neck-pain.html"],
    "post-2025-12-15": ["knee-pain.html", "si-joint-dysfunction.html"],
    "post-2025-12-30-2": ["si-joint-dysfunction.html"],
    "post-2026-01-07": ["si-joint-dysfunction.html", "plantar-fasciitis.html"],
    "post-2026-01-17": ["headache.html", "dizziness.html"],
    "post-2026-01-21": ["hand-numbness.html", "shoulder-pain.html"],
    "post-2026-01-23": ["leg-length-discrepancy.html", "flat-foot.html"],
    "post-2026-02-01": ["neck-pain.html"],
    "post-2026-02-04": ["headache.html"],
    "post-2026-02-07": ["mothers-thumb.html"],
    "post-2026-02-09": ["si-joint-dysfunction.html"],
    "post-2026-02-09-2": ["tmj-disorder.html", "neck-pain.html"],
    "post-2026-02-27": ["si-joint-dysfunction.html", "knee-pain.html"],
    "post-2026-03-05": ["manual-therapy.html", "hip-impingement.html"],
    "post-2026-03-12": ["si-joint-dysfunction.html"],
    "post-2026-03-14": ["piriformis-syndrome.html"],
    "post-2026-03-23-2": ["coccydynia.html", "si-joint-dysfunction.html"],
    "post-2026-04-04": ["neck-pain.html"],
    "post-2026-04-09": ["coccydynia.html", "si-joint-dysfunction.html"],
    "post-2026-04-15": ["tinnitus.html", "neck-pain.html"],
    "post-2026-04-20": ["piriformis-syndrome.html"],
    "post-2026-04-27": ["interscapular-pain.html"],
    "post-2026-05-02": ["flat-foot.html"],
    "post-2026-06-18": ["neck-pain.html", "tinnitus.html"],
    "post-2026-07-08": ["piriformis-syndrome.html"],
    "post-2026-07-22": ["hip-impingement.html"],
    "post-2026-07-23": ["si-joint-dysfunction.html"],
}

# ── 拾初學苑：課程報名分頁 ───────────────────────────────────
# 開新課只要在 SHICHU_COURSES 加一筆 dict（含報名表單連結），重跑 generate.py 即可：
# 總覽頁、課程獨立報名頁、狀態徽章、CTA 全部自動生成。狀態改一個字全站同步。
# SHICHU_LIVE=False 時所有拾初頁掛 noindex 且不進 sitemap（審稿模式）。
SHICHU_LIVE = True
SHICHU_NOTIFY_FORM = "https://forms.gle/bYYvfUe5jYuiEm5R8"   # 開課通知／候補總表單
SHICHU_LINE = "https://lin.ee/V3hrlnt"                        # 拾初官方 LINE

# status: open=報名中 / waitlist=候補登記 / full=已額滿 / planning=籌備中 / closed=已結束
SHICHU_STATUS = {
    "open":     ("🟢", "報名中",   "📝 填寫報名表單"),
    "waitlist": ("🟡", "候補登記", "📩 登記候補"),
    "full":     ("🔴", "已額滿",   "📩 登記候補（釋出名額優先通知）"),
    "planning": ("⚪", "籌備中",   "📩 登記開課通知"),
    "closed":   ("⚫", "已結束",   None),
}

SHICHU_COURSES = [
    dict(
        slug="surface-anatomy-6", status="open",
        kicker="第六屆",
        title="表面解剖觸診與針傷臨床應用工作坊",
        dates="2027/5/16（日）・6/13（日）09:00–17:30，共兩日",
        place="太初中醫診所（台北市中山區復興北路 92 號 6 樓之 1）",
        capacity="16 人小班",
        audience="中華民國合格執業中醫師、中醫醫院見習與實習醫師、各校中醫學系學生；具醫事人員執照、希望提升觸診精準度的醫療專業人員也歡迎參與。",
        form="https://forms.gle/3sV6z5PQhuZECycp7",
        blurb="把平面的解剖圖譜，變成親手摸得到的立體人體。第六屆起課名改為「針傷臨床應用」：觸診之外，一路走到臨床處置。",
        body="""<h2>課程內容</h2>
    <p>觸診，是針傷徒手領域裡基礎中的基礎——觸診手感之於徒手醫師，就如同視力之於眼睛；沒有精準的觸診與定位，再華麗的針法或手法都會失去準星。</p>
    <p>這門兩日工作坊，把課本上平面的解剖圖譜，變成能親手摸到、親手畫出來的立體人體：從骨性標誌到肌群走向、從神經分布到臨床操作，手把手完成每個肌群的徒手辨識與劃記，並以臨床常見的疼痛主訴串接，建立結構導向的診療思路。</p>
    <p><strong>Day 1｜肩頸與上肢：</strong>頸項肌群與神經辨識（斜方肌、胸鎖乳突肌、斜角肌群、Erb 點）、肩帶結構與旋轉肌袖、前臂與手腕肌群；臨床應用實作含 MET（肌肉能量技術）、PRT（姿位放鬆術）與筋膜釋放。</p>
    <p><strong>Day 2｜骨盆與下肢：</strong>髂骨與薦椎觸診、豎脊肌與臀肌群、梨狀肌、髂腰肌，髖膝連動肌群（股三角、髂脛束、鵝足），小腿足踝與步態的動態解剖；臨床應用含髖關節理學檢查、梨狀肌症候群檢查與足踝扭傷紅旗辨識（Ottawa Ankle Rule）。</p>
    <p><strong>歷屆紀錄：</strong>已完成五屆，累計與 80 位中醫師同道交流學習。→ <a href="../articles/tag-表面解剖.html">表面解剖紀錄</a>・<a href="../articles/cat-教學與工作坊.html">教學與工作坊</a></p>""",
        note="名額依報名與完成匯款順序確認；填完報名表後，請加入拾初官方 LINE 私訊小編核對匯款資訊。課程時間、費用、報名流程與退費辦法，以報名表單公告為準。",
    ),
    dict(
        slug="fascia-flow-2027", status="open",
        kicker="何俊賢醫師 主講",
        title="《以筋膜還原結構的流動》兩日精修工作坊",
        dates="2027/1/10（日）・1/24（日）09:00–17:30，共兩日",
        place="太初中醫診所（台北市中山區復興北路 92 號 6 樓之 1）",
        capacity="精緻小班手把手指導 16 位（額滿即止）",
        audience="合格中醫師、見習與實習醫師、中醫系學生，及具醫事執照之專業人員。",
        form="https://forms.gle/DDTnhUEhN8uPdRgV9",
        blurb="觀摩講師操作很容易，但手下的體感需要親自覆核。大幅提高觸診定位與手法演練比重，透由四肢筋膜釋放由表及裡調節內臟功能。",
        body="""<h2>課程內容</h2>
    <p>由<strong>何俊賢醫師（文青堂中醫診所院長）</strong>授課。有別於以往的單日課程，本次升級為「兩日精修工作坊」：大幅提高<strong>「觸診定位」與「手法演練」</strong>的比重，帶領學員透由四肢筋膜釋放，由表及裡調節內臟功能，還原身體結構最自然的動態平衡。</p>""",
        note="報名表單送出後，請加入拾初官方 LINE 私訊小編對帳；完成對帳即正式保留席次。課程費用與退費辦法，以報名表單公告為準。",
    ),
    dict(
        slug="intro-shangke", status="closed",
        kicker="太初・初心苑",
        title="初玩傷科工作坊",
        dates="已結課（曾於太初・初心苑開課）",
        place="太初中醫診所",
        capacity="小班制",
        audience="初次接觸傷科的中醫學弟妹。",
        form=None,
        blurb="傷科的起點不是背手法，而是「玩」——摸得到、做得出來，才會想繼續玩下去。",
        body="""<h2>課程內容</h2>
    <p>為初次接觸傷科的學弟妹設計的入門課。課程從最基礎的手感建立開始，讓每位參與者在動手探索中，長出對傷科的興趣與信心。</p>""",
        note="本課程目前沒有開放梯次；未來若再開設，將於粉專與本頁公告，登記開課通知即可第一時間收到訊息。",
    ),
    dict(
        slug="pelvis-correction", status="closed",
        kicker="太初・初心苑",
        title="骨盆錯位認識與校正實作",
        dates="已結課（曾於太初・初心苑開課）",
        place="太初中醫診所",
        capacity="小班制",
        audience="中醫師與醫學生。",
        form=None,
        blurb="骨盆錯位至少要從 XYZ 三個軸向來觸診分析——絕不是「左右各凹一下、咖啦一聲」就調整完成。",
        body="""<h2>課程內容</h2>
    <p>骨盆是人體核心樞紐，其錯位至少要從 XYZ 三個軸向來觸診分析。課程整理骨盆的結構學理、三軸向觸診評估與校正手法實作，理解「調骨盆，調的是骨盆的回正能力」。</p>""",
        note="本課程目前沒有開放梯次；未來若再開設，將於粉專與本頁公告，登記開課通知即可第一時間收到訊息。",
    ),
]

# 疼痛指南主題頁（conditions/）：檔名 → (顯示標題, 一句話說明)。新增主題頁時加一行即可。
CONDITION_PAGES = {
    "low-back-pain.html": ("腰痛與下背痛",
                           "「腰痛」只是總稱，底下是好幾種來源不同的問題。急性與慢性怎麼分、影像與疼痛的落差、結構／肌肉／神經三層怎麼解。"),
    "piriformis-syndrome.html": ("梨狀肌症候群",
                                 "久坐就痛、從椅子起身最痛的臀部深處痠麻，常被當成椎間盤壓迫的坐骨神經痛。"),
    "coccydynia.html": ("尾椎痛",
                        "坐著就痛、站起來反而好一些。影像常看不出問題，而真正的源頭也未必在尾椎本身。"),
    "si-joint-dysfunction.html": ("薦髂關節障礙",
                                  "下背痛偏一側、指得出「就是這一點」。上下樓梯與翻身會痛，腰椎影像卻沒異常。"),
    "tmj-disorder.html": ("顳顎關節障礙",
                          "張口卡卡、下巴喀喀作響、咀嚼痠痛，甚至連帶耳悶與頭痛。牙齒沒問題，卻還是不舒服。"),
    "plantar-fasciitis.html": ("足底筋膜炎",
                               "早上下床第一步最痛，走幾步反而緩解。「長骨刺」並不是腳跟痛的原因。"),
    "flat-foot.html": ("足弓塌陷與鞋墊",
                       "被說扁平足、該配鞋墊？除了先天結構性問題，多數情況值得先恢復排列與控制，再決定要不要靠輔具。"),
    "hand-numbness.html": ("手麻",
                           "不一定是頸椎壓迫。從頸椎、胸廓出口到腕隧道，沿路有多個可能卡住的位置。"),
    "mothers-thumb.html": ("媽媽手",
                           "抱小孩、擰毛巾就痛在拇指根部。產前產後成因不同，而手腕常只是上游張力的終點。"),
    "leg-length-discrepancy.html": ("長短腳",
                                    "約九成的長短腳骨頭並沒有比較短，而是骨盆位置跑掉了。買鞋墊前，先分清楚是哪一種。"),
    "neck-pain.html": ("頸痛",
                       "影像上的退化與突出很常見，卻未必是痛的原因。認識肌肉失衡與影像之間的落差。"),
    "headache.html": ("頭痛",
                      "痛在前額與太陽穴，源頭卻可能在後頸。認識頸因性頭痛的辨識線索與危險徵象。"),
    "tinnitus.html": ("耳鳴",
                      "耳朵檢查正常卻一直響？如果咬牙、轉頭會改變聲音，那可能不是耳朵的問題。"),
    "dizziness.html": ("頭暈與眩暈",
                       "天旋地轉、頭昏飄飄、快要昏倒——這幾種暈的成因完全不同，先分清楚方向才會對。"),
    "shoulder-pain.html": ("肩痛：夾擠與五十肩",
                           "不是所有肩痛都是五十肩。別人幫你抬手臂抬不抬得起來，是最關鍵的分辨。"),
    "hip-impingement.html": ("髖關節夾擠",
                             "蹲不下去、盤腿卡卡、鼠蹊深處痛。夾擠常是結果——腰椎、骨盆、髖這組齒輪先卡住了。"),
    "knee-pain.html": ("膝蓋痛",
                       "上下樓梯痛、久坐起身卡卡。膝蓋夾在髖與踝之間，源頭常在骨盆帶或足弓。"),
    "manual-therapy.html": ("骨頭真的會「跑掉」嗎？",
                            "痛了就是跑掉、喬回去就會好？影像研究顯示徒手治療有效，但機制不是把關節推回原位。"),
    "ear-fullness.html": ("耳悶",
                          "躺下來就通、站起來又悶，講話還有回音。檢查正常時，問題可能出在耳咽管「該關的時候關不上」。"),
    "interscapular-pain.html": ("膏肓痛",
                                "肩胛骨中間那條深層痠痛，按了鬆一下、隔天照樣回來。這一區的肌肉多半不是太緊，而是被拉長。"),
}

# 標籤 → 對應的疼痛指南主題頁（標籤頁頂端自動掛連結；一個標籤可對多篇）
TAG_CONDITIONS = {
    "徒手治療": ["manual-therapy.html"],
    "骨盆": ["low-back-pain.html", "si-joint-dysfunction.html", "leg-length-discrepancy.html",
             "manual-therapy.html", "piriformis-syndrome.html", "coccydynia.html"],
    "薦髂關節": ["si-joint-dysfunction.html", "piriformis-syndrome.html", "coccydynia.html"],
    "髖・腹股溝": ["piriformis-syndrome.html", "si-joint-dysfunction.html"],
    "尾椎": ["coccydynia.html", "si-joint-dysfunction.html"],
    "下背・腰": ["low-back-pain.html", "si-joint-dysfunction.html", "piriformis-syndrome.html"],
    "顳顎關節": ["tmj-disorder.html", "tinnitus.html"],
    "顱頸整合": ["tmj-disorder.html", "headache.html", "tinnitus.html"],
    "足・踝": ["plantar-fasciitis.html", "leg-length-discrepancy.html"],
    "肩頸": ["neck-pain.html", "interscapular-pain.html", "shoulder-pain.html",
             "headache.html", "hand-numbness.html"],
    "手肘・手腕": ["hand-numbness.html", "shoulder-pain.html"],
    "頭痛・偏頭痛": ["headache.html", "neck-pain.html"],
    "耳鳴・耳悶": ["tinnitus.html", "ear-fullness.html", "tmj-disorder.html"],
    "暈眩": ["dizziness.html", "neck-pain.html"],
    "落枕": ["neck-pain.html", "interscapular-pain.html"],
}

# 主題導言：萃取自醫師歷年文章中的治療觀念（醫師觀點，非診療建議）
TAG_INTROS = {
    "骨盆": "調骨盆，不是把骨頭「喬正」到某個絕對正確的位置——而是調「骨盆的回正能力」，把能隨日常活動變化調節的活動能力找回來。骨盆是身體的避震器與力量傳遞的中繼站，活動力喪失的原因可能在關節囊韌帶、肌肉筋膜張力或關節錯移，需要精密的檢查與診斷，而非一體適用的快速手法。以下是診間關於骨盆的觀察與紀錄。",
    "肩頸": "肩頸的問題，通常不只是肩頸的事。人是連貫的系統——胸廓、肩胛、甚至下背的失能，都可能讓肩頸代償受累；痛哪治哪往往不夠，得找出真正失能的源頭。肩頸的張力也會向上牽動顱骨與顏面，衍生頭痛、耳悶、失眠等看似無關的症狀。以下是相關的醫案與衛教紀錄。",
    "下背・腰": "腰椎的先天設計是「穩定軀幹」；當胸椎卡住、骨盆失能，本該穩定的腰就被迫代償活動，久了痠痛通通一起來。久坐不動會讓韌帶疲乏（潛變）、保護反射失靈——有一種「緊」其實是「累」，越拉筋反而越痛。修復失能的源頭，而不是只放鬆痛處，是處理下背痛的核心思路。",
    "膝蓋": "膝關節是「穩定性關節」，位在髖—膝—踝力學連線的中段；會痛，常是因為它長期做了本不屬於它該做的事——鄰近關節的牽連、抑制與代償而來。影像上有骨刺、退化，不等於就是疼痛的原因，更不等於只能換關節。找出力學鏈上真正失能的環節，膝蓋才有機會真正休息。",
    "薦髂關節": "薦髂關節是承接上下半身力量的「大齒輪」——健康的骨盆不是只要「正」，更要「活」。走路、彎腰時它必須有極微小而滑順的點頭與滑動；一旦卡死，衝擊力往下丟給膝蓋、往上卡住腰椎，痛點看似到處跑，源頭卻是同一個。以下是關於薦髂關節的醫案與思考。",
    "尾椎": "尾椎痛,尾椎常常是無辜的。坐下時理想的受力點是兩側坐骨結節;當骨盆失衡翻轉,尾椎被迫代班去撞擊椅面——拿身體最脆弱的尾巴骨當避震器,壓迫感怎麼會不重?所以「尾椎痛不一定調尾椎」,先確認問題是不是出在骨盆與薦髂關節,才是有效率的處理方式。",
    "顳顎關節": "顳顎關節（TMJ）的痠痛，兇手常常不在關節本身。若張口順暢、路徑正直，「發炎」往往只是結果——真正的拉力可能來自顱骨排列、頸部肌群張力，甚至更遠端的結構。從全身大結構下手，而不是只盯著局部關節，是處理顳顎問題的基本視角。",
    "頭痛・偏頭痛": "檢查都正常、卻反覆發作的頭痛，臨床上有很高比例與肌筋膜失能有關——高位頸椎、胸鎖乳突肌、枕下肌群的張力，都可能是幕後推手。看似內科的問題，實則是結構的問題；這也是許多患者驚訝的一句話：「原來長年頭痛，可以看中醫傷科！」",
    "暈眩": "排除器質性病變後，許多「浮浮的、像暈船」的暈眩，源自頸部本體感覺的紊亂。胸鎖乳突肌是頭部的「導航舵」，枕下肌群負責頭頸的微調穩定——當它們失能或高位頸椎錯位，大腦收到的「頭在哪裡」訊號就會失真。處理頸部結構，常是這類暈眩的關鍵。",
    "耳鳴・耳悶": "對於耳鳴，始終不敢妄言「完全治癒」。但檢查正常、被告知「學著和平共處」的耳鳴耳悶，仍有可以努力的空間——耳道聽骨與耳周肌群連著顳骨，顱骨排列、頸椎筋膜張力都可能參與其中。透過內傷併治的整合處置，讓聲音變小、穩定在可忽略的日常，是目前能盡的最大努力。",
    "產後・孕期": "懷孕與生產，是骨盆帶承受最大變化的時期。產後的腰痛、恥骨痛、尾椎不適，多與薦髂關節、恥骨聯合未回到該有的活動狀態有關；剖腹產的疤痕也可能抑制核心發力。處理方式是徒手與針灸並用，必要時與產後運動、震波等跨專業合作——複雜的問題，本來就需要整合的答案。",
    "乾針／超音波針刀": "乾針是針對激痛點與失能肌筋膜的精準治療——透過準確的評估找到真正的問題肌群，往往幾針就能截斷疼痛的惡性循環。慢性疼痛還會引發中樞敏感化，此時配合中藥的化學性調理雙管齊下更有效率；深層頑固的沾黏，則輔以超音波導引針刀精準處理。持有瑞士 D.G.S.A 官方認證，以下是相關的臨床紀錄。",
    "徒手治療": "徒手治療是投入最深的治療方式，原因很簡單：只要有雙手，就能處理大部分筋骨疼痛的問題。從中醫骨傷科到 MET、PRT、PNF、顱薦與疤痕鬆解，各門各派殊途同歸——重點從來不是把骨頭「喬正」，而是恢復結構該有的功能與活動能力。以下是相關的徒手治療紀錄與學習軌跡。",
    "疤痕鬆解": "疤痕不只是皮膚表面的一條線。多層次的組織在縫合癒合後，排列總不如原生的滑順，這個糾結的節點對肌筋膜力量傳遞的影響常超乎預期——剖腹產疤痕可能抑制核心發力，二十年的舊疤也可能牽動遠端關節的疼痛。疤痕鬆解的手法極輕極柔，卻能讓與疤痕相處多年的主人明顯感受到變化。以下是相關的臨床紀錄。",
    "顱頸整合": "頭顱與顏面由二十二塊骨頭組成，顱縫在教科書上歸為「不可動關節」，其間卻存在微小而精細的活動。長期的姿態與筋膜張力不均，會默默改變顱骨系統的平衡，衍生慢性頭痛、單側鼻塞、顳顎障礙、大小臉等看似無關的問題。處理顱骨用的是精細輕巧的手法——死推硬擠沒有作用，只會造成傷害。以下是顱頸領域的紀錄與思考。",
    "落枕": "偶爾一次落枕，多半休息幾天就過去；反覆發作的落枕，就值得當作警訊——脖子常只是承受結果的地方，肩胛與背部支撐系統的失衡，才是讓頸部一再「閃到」的原因。處理當下的疼痛之外，找出反覆發作的源頭，才能真正斷根。",
    "中藥調理": "在這套診療架構裡，徒手與針刺處理「物理性」的結構問題，中藥則負責「化學性」的體質調理——慢性疼痛引發的中樞敏感化、產後的氣血修復、睡眠與腸胃的失衡，都是方藥著力的地方。物理性與化學性雙管齊下，常比單打獨鬥更有效率，也是中醫師「內傷併治」的優勢所在。",
    "腸胃・胃食道逆流": "脹氣、排便不順、胃食道逆流，未必只是腸胃本身的事。腹腔的筋膜與核心肌群、骨盆的空間結構，都可能參與其中——臨床上不乏處理結構之後，長年的腸胃困擾跟著改善的例子。當然，內科的評估與方藥調理依然是基本功；結構與內科並行，才是完整的處理。",
    "手肘・手腕": "網球肘、媽媽手、手腕痛，常被當成單純的局部過度使用；但手是力學鏈的末端，肩頸與肩胛的支撐失能，常讓手肘手腕承擔了不屬於它們的工作。治療局部之外，把近端的源頭一併找出來，復發的機會才能真正下降。",
    "足・踝": "足弓是人體的地基，也是天然的避震器。足底筋膜、足跟與腳踝的疼痛，除了局部的問題，也要往上檢查整條力線——踝、膝、骨盆的排列與活動度，都可能把壓力集中到腳底。地基穩了，上面的結構才能省力。",
    "表面解剖": "表面解剖與觸診，是針傷徒手醫師的基本功——沒有精準的觸診與定位，再華麗的針法或手法都會失去準星。面對有溫度、有厚度的人體，把每一塊骨頭的相對位置、每一條肌肉的走向與張力一一摸清楚，是開設工作坊、回校園分享時最想傳遞的核心能力。",
    "經典・內經": "無論時代如何變遷，古今中外醫學所面對的，始終是同一副遵循相同運作機制的人體。《內經》、《傷寒論》的條文不是拿來供著的——把經典的描述放回解剖與臨床現場相互印證，常有意想不到的交會。正如《素問》所言：「智者察同，愚者察異。」",
    "美顏針": "美顏針（F.A.C.E.）著眼的不只是外觀。顏面的輪廓、對稱與緊緻，本質上反映著顱面肌群與筋膜的張力平衡——與顱頸結構的整合處理相互搭配，從支撐的根本著手，改善的常不只是鏡子裡的樣子，也包括頭面部的緊繃與循環。",
}


def fix(s):
    """臉書匯出檔的 UTF-8 被誤存成 latin-1，逐字串修正。"""
    if isinstance(s, str):
        try:
            return s.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return s
    if isinstance(s, list):
        return [fix(x) for x in s]
    if isinstance(s, dict):
        return {k: fix(v) for k, v in s.items()}
    return s


def get_text(post):
    for d in post.get("data", []):
        if "post" in d:
            return d["post"].strip()
    return ""


def get_media(post):
    out = []
    for att in post.get("attachments", []):
        for a in att.get("data", []):
            m = a.get("media")
            if m and m.get("uri"):
                uri = m["uri"]
                out.append((uri, uri.lower().endswith((".mp4", ".mov"))))
    return out


def classify(text):
    best, best_score = FALLBACK_CATEGORY, 0
    for name, words in CATEGORIES:
        score = sum(1 for w in words if w in text)
        if score > best_score:
            best, best_score = name, score
    return best


def find_tags(text):
    """相關性計分：關鍵詞出現次數＋標題命中加權，每篇最多取 3 個主軸標籤。"""
    title_line = text.split("\n", 1)[0]
    scored = []
    for name, words in TAGS.items():
        occurrences = sum(text.count(w) for w in words)
        if occurrences == 0:
            continue
        title_hit = any(w in title_line for w in words)
        # 相關門檻（避免「放射到腳踝」這類順帶一提的弱關聯誤標）：
        # 標題命中、或出現 3 次以上、或出現 2 次且首次出現在文章前 1/4（主題詞會早早登場）
        first_pos = min(text.find(w) for w in words if w in text)
        early = first_pos < len(text) * 0.25
        if not (title_hit or occurrences >= 3 or (occurrences >= 2 and early)):
            continue
        score = occurrences + (5 if title_hit else 0)
        scored.append((score, name))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [name for _, name in scored[:MAX_TAGS]]


def make_title(text, date):
    first = text.split("\n", 1)[0].strip()
    if first.startswith("【") and "】" in first:
        first = first[1 : first.index("】")].strip()
    if len(first) > 40:
        first = first[:40] + "…"
    return first or f"{date} 貼文"


def make_excerpt(text):
    """摘要去掉開頭的【標題】前綴（列表頁標題已顯示，避免重複），再取前 80 字。"""
    src = text.strip()
    if src.startswith("【"):
        end = src.find("】", 0, 60)
        if end != -1:
            src = src[end + 1 :].lstrip(" 　\n")
    src = src.replace("\n", " ")
    return src[:80] + ("…" if len(src) > 80 else "")


def paragraphs(text):
    blocks = [b.strip() for b in text.split("\n\n") if b.strip()]
    return "\n".join(
        "<p>" + html.escape(b).replace("\n", "<br>\n") + "</p>" for b in blocks
    )


def img_dims(path):
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None


def compress_image(dest):
    """就地壓縮：EXIF 轉正、最長邊縮到 MAX_IMG_EDGE、JPEG 品質 75。"""
    try:
        with Image.open(dest) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            im.thumbnail((MAX_IMG_EDGE, MAX_IMG_EDGE))
            im.save(dest, "JPEG", quality=75, optimize=True, progressive=True)
    except Exception:
        pass


def footer_html(p):
    return f"""  <footer class="site-footer">
    <nav class="footer-nav">
      <a href="{p}index.html">首頁</a>
      <a href="{p}articles/index.html">文章</a>
      <a href="{p}services.html">診療項目</a>
      <a href="{p}conditions/index.html">疼痛指南</a>
      <a href="{p}faq.html">初診須知</a>
      <a href="{p}courses.html">教學與工作坊</a>
      <a href="{p}shichu/index.html">拾初學苑</a>
      <a href="{p}clinic.html">門診資訊</a>
      <a href="{p}about.html">關於醫師</a>
      <a href="{p}network.html">跨專業醫療照護網絡</a>
      <a href="{p}feed.xml">RSS</a>
    </nav>
    <p class="footer-contact">太初中醫 02-2777-5800・東門中醫 02-2343-2000
      <a class="cta line" href="{LINE_URL}" target="_blank" rel="noopener">LINE 線上預約</a></p>
    <p class="footer-social">
      <a href="{FB_URL}" target="_blank" rel="noopener">Facebook</a>・
      <a href="{IG_URL}" target="_blank" rel="noopener">Instagram</a></p>
    <p>{COPYRIGHT}・<a href="{p}privacy.html">隱私權與免責聲明</a></p>
  </footer>"""


def page(title, body, css_prefix="../", current="articles", desc=None,
         url_path=None, og_image=None, extra_head="", published=None):
    nav = {
        "index": (f"{css_prefix}index.html", "首頁"),
        "articles": (f"{css_prefix}articles/index.html", "文章"),
        "services": (f"{css_prefix}services.html", "診療項目"),
        "conditions": (f"{css_prefix}conditions/index.html", "疼痛指南"),
        "courses": (f"{css_prefix}courses.html", "教學與工作坊"),
        "shichu": (f"{css_prefix}shichu/index.html", "拾初學苑"),
        "clinic": (f"{css_prefix}clinic.html", "門診資訊"),
        "about": (f"{css_prefix}about.html", "關於醫師"),
        "network": (f"{css_prefix}network.html", "醫療照護網"),
    }
    cur_attr = ' aria-current="page"'
    nav_html = "\n      ".join(
        f'<a href="{href}"{cur_attr if key == current else ""}>{label}</a>'
        for key, (href, label) in nav.items()
    )
    full_title = f"{title}｜{SITE_TITLE}"
    head_extra = []
    if desc:
        head_extra.append(f'<meta name="description" content="{html.escape(desc)}">')
    og_url = f"{SITE_URL}/{url_path}" if url_path is not None else SITE_URL + "/"
    og_img = f"{SITE_URL}/{og_image or COVER}"
    head_extra += [
        f'<link rel="canonical" href="{html.escape(og_url)}">',
        '<meta property="og:type" content="article">' if css_prefix == "../"
        else '<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{html.escape(full_title)}">',
        f'<meta property="og:description" content="{html.escape(desc or SUBTITLE)}">',
        f'<meta property="og:url" content="{html.escape(og_url)}">',
        f'<meta property="og:image" content="{html.escape(og_img)}">',
        f'<meta property="og:site_name" content="{SITE_TITLE}">',
        '<meta property="og:locale" content="zh_TW">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<link rel="icon" type="image/svg+xml" href="{css_prefix}favicon.svg">',
        f'<link rel="apple-touch-icon" href="{css_prefix}apple-touch-icon.png">',
        f'<link rel="manifest" href="{css_prefix}site.webmanifest">',
        '<meta name="theme-color" content="#2f5d50">',
        f'<link rel="alternate" type="application/rss+xml" title="{SITE_TITLE}" href="{css_prefix}feed.xml">',
    ]
    og_dims = img_dims(SITE / (og_image or COVER))
    if og_dims:
        head_extra += [
            f'<meta property="og:image:width" content="{og_dims[0]}">',
            f'<meta property="og:image:height" content="{og_dims[1]}">',
        ]
    if published:
        head_extra.append(
            f'<meta property="article:published_time" content="{published}">')
    head_html = "\n  ".join(head_extra)
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(full_title)}</title>
  {GA_SNIPPET}
  {head_html}{extra_head}
  <link rel="stylesheet" href="{css_prefix}css/fonts.css">
  <link rel="stylesheet" href="{css_prefix}css/style.css?v={CSS_V}">
</head>
<body>
  <header class="site-header">
    <h1 class="site-title"><a href="{css_prefix}index.html">{SITE_TITLE}</a></h1>
    <p class="site-subtitle">{SUBTITLE}</p>
    <nav class="site-nav">
      {nav_html}
    </nav>
  </header>

  <main>
{body}
  </main>

{footer_html(css_prefix)}
</body>
</html>
"""


def chip_links(category=None, tags=(), prefix=""):
    cats = category if isinstance(category, (list, tuple)) else ([category] if category else [])
    parts = []
    for c in cats:
        parts.append(f'<a class="tag" href="{prefix}cat-{c}.html">{c}</a>')
    for t in tags:
        parts.append(f'<a class="tag" href="{prefix}tag-{t}.html">{t}</a>')
    return "".join(parts)


def listing_items(entries, link_prefix=""):
    out = []
    for e in entries:
        out.append(
            f"""      <li>
        <a href="{link_prefix}{e['slug']}.html">{html.escape(e['title'])}</a>
        <span class="meta">{e['date']}{chip_links(e['category'], e['tags'], prefix=link_prefix)}</span>
        <p class="excerpt">{html.escape(e['excerpt'])}</p>
      </li>"""
        )
    return "\n".join(out)


def listing_by_year(entries):
    body = []
    by_year = {}
    for e in entries:
        by_year.setdefault(e["date"][:4], []).append(e)
    for year in sorted(by_year, reverse=True):
        body.append(f"    <h2>{year} 年（{len(by_year[year])} 篇）</h2>")
        body.append('    <ul class="article-list">')
        body.append(listing_items(by_year[year]))
        body.append("    </ul>")
    return "\n".join(body)


def listing_page(title, entries, intro=""):
    body = [f"    <h1>{html.escape(title)}</h1>"]
    if intro:
        body.append(f"    <p>{intro}</p>")
    body.append(listing_by_year(entries))
    return "\n".join(body)


def related_entries(entry, entries, n=4):
    scored = []
    for other in entries:
        if other["slug"] == entry["slug"]:
            continue
        score = 2 * len(set(entry["tags"]) & set(other["tags"]))
        if other["category"] == entry["category"]:
            score += 1
        if score > 0:
            scored.append((score, other["date"], other))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [s[2] for s in scored[:n]]


def article_jsonld(e, first_image):
    img = f"{SITE_URL}/{first_image}" if first_image else f"{SITE_URL}/{COVER}"
    data = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": e["title"],
        "datePublished": e["date"],
        "inLanguage": "zh-Hant",
        "image": img,
        "url": f"{SITE_URL}/articles/{e['slug']}.html",
        "author": {"@type": "Person", "name": "黃彥鈞",
                   "url": f"{SITE_URL}/about.html", "jobTitle": "中醫師"},
        "publisher": {"@type": "Person", "name": "黃彥鈞"},
        "description": e["excerpt"],
    }
    crumbs = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "首頁", "item": f"{SITE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": e["category"],
             "item": f"{SITE_URL}/articles/cat-{e['category']}.html"},
            {"@type": "ListItem", "position": 3, "name": e["title"]},
        ],
    }
    return ("\n  <script type=\"application/ld+json\">"
            + json.dumps(data, ensure_ascii=False)
            + "</script>\n  <script type=\"application/ld+json\">"
            + json.dumps(crumbs, ensure_ascii=False) + "</script>")


def main():
    with open(POSTS_JSON) as f:
        posts = fix(json.load(f))

    MEDIA_OUT.mkdir(parents=True, exist_ok=True)
    ARTICLES.mkdir(exist_ok=True)

    # 第一輪：整理資料
    entries = []
    skipped = 0
    day_counter = {}
    for post in sorted(posts, key=lambda p: p.get("timestamp", 0)):
        ts = post.get("timestamp")
        text = get_text(post)
        media = get_media(post)
        if not ts or not text:
            skipped += 1
            continue
        if "shared" in post.get("title", "").lower():
            skipped += 1
            continue
        if len(text) < 300 and any(w in text for w in ANNOUNCE_WORDS):
            skipped += 1
            continue
        date = datetime.date.fromtimestamp(ts).isoformat()
        day_counter[date] = day_counter.get(date, 0) + 1
        slug = f"post-{date}" + (f"-{day_counter[date]}" if day_counter[date] > 1 else "")
        if slug in EXCLUDE_POSTS:
            skipped += 1
            continue
        entries.append(
            dict(
                date=date, slug=slug, text=text, media=media,
                title=TITLE_OVERRIDES.get(slug) or make_title(text, date),
                excerpt=EXCERPT_OVERRIDES.get(slug) or make_excerpt(text),
                category=CATEGORY_OVERRIDES.get(slug, classify(text)),
                tags=TAG_OVERRIDES.get(slug, find_tags(text)),
            )
        )

    # 網站原生新文章（2026-07-22 起）：posts/YYYY-MM-DD*.txt，檔案內容即內文
    # （首行可用【標題】格式）；同名資料夾內的圖片／影片為附圖，依檔名排序，
    # 檔名需全站唯一（建議用日期開頭）。與 FB 匯出舊文共用分類/標籤/標題/摘要核定管線。
    posts_dir = SITE / "posts"
    if posts_dir.exists():
        for f in sorted(posts_dir.glob("*.txt")):
            m = re.match(r"(\d{4}-\d{2}-\d{2})", f.stem)
            text = f.read_text(encoding="utf-8").strip()
            if not m or not text:
                continue
            date = m.group(1)
            day_counter[date] = day_counter.get(date, 0) + 1
            slug = f"post-{date}" + (f"-{day_counter[date]}" if day_counter[date] > 1 else "")
            media_dir = posts_dir / f.stem
            media = []
            if media_dir.is_dir():
                media = [(str(p), p.suffix.lower() in (".mp4", ".mov"))
                         for p in sorted(media_dir.iterdir())
                         if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".mp4", ".mov")]
            entries.append(
                dict(
                    date=date, slug=slug, text=text, media=media,
                    title=TITLE_OVERRIDES.get(slug) or make_title(text, date),
                    excerpt=EXCERPT_OVERRIDES.get(slug) or make_excerpt(text),
                    category=CATEGORY_OVERRIDES.get(slug, classify(text)),
                    tags=TAG_OVERRIDES.get(slug, find_tags(text)),
                )
            )

    # 排序後建「同分類上一篇/下一篇」對照表（新→舊）
    entries.sort(key=lambda e: e["date"], reverse=True)
    by_cat = {}
    for e in entries:
        by_cat.setdefault(e["category"], []).append(e)
    neighbors = {}
    for lst in by_cat.values():
        for i, e in enumerate(lst):
            neighbors[e["slug"]] = (lst[i - 1] if i > 0 else None,
                                    lst[i + 1] if i + 1 < len(lst) else None)

    # 第二輪：寫文章頁（媒體複製＋壓縮、麵包屑、JSON-LD、作者框、CTA、前後篇、延伸閱讀）
    compressed = 0
    for e in entries:
        media_html, first_image = [], None
        for uri, is_video in e["media"]:
            src = Path(uri) if Path(uri).is_absolute() else EXPORT / uri
            if not src.exists():
                continue
            dest = MEDIA_OUT / src.name
            if not dest.exists():
                shutil.copy2(src, dest)
                if not is_video and dest.stat().st_size > COMPRESS_MIN_BYTES:
                    compress_image(dest)
                    compressed += 1
            rel = f"../images/posts/{src.name}"
            if is_video:
                media_html.append(
                    f'<video controls preload="metadata" src="{rel}"></video>'
                )
            else:
                dims = img_dims(dest)
                size_attr = f' width="{dims[0]}" height="{dims[1]}"' if dims else ""
                media_html.append(
                    f'<img src="{rel}" alt="{html.escape(e["title"])}"{size_attr} loading="lazy">'
                )
                if first_image is None:
                    first_image = f"images/posts/{src.name}"

        newer, older = neighbors[e["slug"]]
        nav_links = []
        if newer:
            nav_links.append(
                f'<a class="newer" href="{newer["slug"]}.html">'
                f'<span class="dir">‹ 較新一篇</span>{html.escape(newer["title"])}</a>')
        if older:
            nav_links.append(
                f'<a class="older" href="{older["slug"]}.html">'
                f'<span class="dir">較舊一篇 ›</span>{html.escape(older["title"])}</a>')
        post_nav_html = (
            f'\n\n    <nav class="post-nav" aria-label="同分類前後篇">\n      '
            + "\n      ".join(nav_links) + "\n    </nav>"
        ) if nav_links else ""

        # 指南導引：把讀完醫案的人接到對應的疼痛指南深度頁
        guide_html = ""
        guides = ARTICLE_GUIDES.get(e["slug"], [])
        if guides:
            gitems = "\n".join(
                f'        <li><a href="../conditions/{g}">{CONDITION_PAGES[g][0]}</a>'
                f'——{CONDITION_PAGES[g][1]}</li>'
                for g in guides if g in CONDITION_PAGES
            )
            if gitems:
                guide_html = f"""
    <section class="related guide-xref">
      <h2>想了解更完整的成因與就醫時機</h2>
      <ul>
{gitems}
      </ul>
    </section>"""

        related = related_entries(e, entries)
        related_html = ""
        if related:
            items = "\n".join(
                f'        <li><a href="{r["slug"]}.html">{html.escape(r["title"])}</a>'
                f'<span class="meta">{r["date"]}</span></li>'
                for r in related
            )
            related_html = f"""
    <section class="related">
      <h2>延伸閱讀</h2>
      <ul>
{items}
      </ul>
    </section>"""

        body = f"""    <nav class="breadcrumb"><a href="../index.html">首頁</a> › <a href="cat-{e['category']}.html">{e['category']}</a> › <span>{html.escape(e['title'])}</span></nav>

    <article class="post">
      <h1>{html.escape(e['title'])}</h1>
      <p class="post-meta">{e['date']}　{chip_links([e['category']] + EXTRA_CATEGORIES.get(e['slug'], []), e['tags'])}</p>
{paragraphs(e['text'])}
{chr(10).join(media_html)}
    </article>

    <aside class="author-box">
      <img src="../images/portrait-square.jpg" alt="黃彥鈞 中醫師" width="320" height="320" loading="lazy">
      <div>
        <p class="author-name">文｜黃彥鈞 中醫師</p>
        <p class="author-desc">太初中醫・東門中醫醫師，擅長以乾針與徒手治療處理肌筋膜疼痛與結構問題，並以針藥併用調理內科病症。本文為衛教知識分享，實際診斷與治療請以門診評估為準。</p>
        <p class="author-more"><a href="../about.html">認識醫師與完整資歷 →</a></p>
      </div>
    </aside>

    <div class="cta-box">
      <p>有類似的困擾想諮詢？</p>
      <p><a class="cta" href="../clinic.html">📅 門診時間・預約掛號</a>
      <a class="cta line" href="{LINE_URL}" target="_blank" rel="noopener">💬 LINE 線上預約</a></p>
    </div>{guide_html}{post_nav_html}{related_html}"""
        (ARTICLES / f"{e['slug']}.html").write_text(
            page(e["title"], body, desc=e["excerpt"],
                 url_path=f"articles/{e['slug']}.html", og_image=first_image,
                 extra_head=article_jsonld(e, first_image),
                 published=e["date"]),
            encoding="utf-8",
        )

    latest_date = entries[0]["date"] if entries else datetime.date.today().isoformat()

    # 分類頁
    cat_names = [c[0] for c in CATEGORIES] + [FALLBACK_CATEGORY]
    cat_counts = {}
    for name in cat_names:
        subset = [e for e in entries
                  if name in [e["category"]] + EXTRA_CATEGORIES.get(e["slug"], [])]
        cat_counts[name] = len(subset)
        if not subset:
            continue
        (ARTICLES / f"cat-{name}.html").write_text(
            page(f"{name}（分類）", listing_page(f"分類：{name}", subset),
                 desc=f"黃彥鈞中醫師「{name}」分類文章，共 {len(subset)} 篇。",
                 url_path=f"articles/cat-{name}.html"),
            encoding="utf-8",
        )

    # 標籤頁
    tag_counts = {}
    for name in TAGS:
        subset = [e for e in entries if name in e["tags"]]
        tag_counts[name] = len(subset)
        if not subset:
            continue
        intro = TAG_INTROS.get(name)
        intro_html = (
            f'    <div class="tag-intro"><p>{intro}</p>'
            '<p class="intro-note">—— 摘自黃彥鈞醫師的臨床文章；內容為衛教觀點分享，'
            '實際診斷與治療請以門診評估為準。</p></div>\n'
            if intro else ""
        )
        # 對應的疼痛指南主題頁（若有）
        guides = [g for g in TAG_CONDITIONS.get(name, []) if g in CONDITION_PAGES]
        guide_html = ""
        if guides:
            links = "・".join(
                f'<a href="../conditions/{g}">{CONDITION_PAGES[g][0]}</a>' for g in guides
            )
            guide_html = (f'    <p class="guide-link">📖 深入了解：{links}'
                          f'（疼痛指南主題頁）</p>\n')
        desc = (intro[:90] + "…") if intro else f"黃彥鈞中醫師關於「{name}」的文章，共 {len(subset)} 篇。"
        (ARTICLES / f"tag-{name}.html").write_text(
            page(f"{name}（主題）",
                 f"    <h1>主題：{name}</h1>\n" + intro_html + guide_html
                 + listing_by_year(subset),
                 desc=desc,
                 url_path=f"articles/tag-{name}.html"),
            encoding="utf-8",
        )

    # 文章總列表
    nav_cats = "".join(
        f'<a class="tag" href="cat-{n}.html">{n}（{cat_counts[n]}）</a>'
        for n in cat_names if cat_counts[n]
    )
    # 全文搜尋索引（給站內搜尋用）
    search_index = [
        {"t": e["title"], "u": e["slug"], "d": e["date"],
         "g": e["tags"], "x": e["text"][:1500]}
        for e in entries
    ]
    # 疼痛指南頁也納入站內搜尋（連結相對於 articles/）
    search_index += [
        {"t": f"{t}｜疼痛指南", "u": f"../conditions/{g[:-5]}", "d": "疼痛指南",
         "g": ["疼痛指南"], "x": d}
        for g, (t, d) in CONDITION_PAGES.items()
    ]
    (SITE / "search-index.json").write_text(
        json.dumps(search_index, ensure_ascii=False), encoding="utf-8"
    )

    search_ui = """    <div class="search-box">
      <input type="search" id="q" placeholder="🔍 搜尋文章：症狀、療法、關鍵字⋯" autocomplete="off">
    </div>
    <div id="sr"></div>
    <div id="listing">"""
    search_js = """    </div>
    <script>
    (function(){
      var q=document.getElementById('q'),sr=document.getElementById('sr'),
          listing=document.getElementById('listing'),idx=null,timer=null;
      function esc(s){return s.replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
      var loading=null;
      function load(){if(!loading){loading=fetch('../search-index.json').then(function(r){return r.json();}).then(function(d){idx=d;return d;});}return loading;}
      q.addEventListener('focus',load,{once:true});
      q.addEventListener('input',function(){clearTimeout(timer);timer=setTimeout(run,200);});
      function run(){
        var s=q.value.trim();
        if(!s){sr.innerHTML='';listing.style.display='';return;}
        var go=function(){
          var terms=s.toLowerCase().split(/\\s+/);
          var res=[];
          for(var i=0;i<idx.length;i++){
            var a=idx[i],hay=(a.t+'\\n'+a.g.join(' ')+'\\n'+a.x).toLowerCase(),score=0,ok=true;
            for(var j=0;j<terms.length;j++){
              var w=terms[j];
              if(hay.indexOf(w)===-1){ok=false;break;}
              if(a.t.toLowerCase().indexOf(w)>-1)score+=10;
              for(var k=0;k<a.g.length;k++){if(a.g[k].toLowerCase().indexOf(w)>-1){score+=5;break;}}
              score+=Math.min(a.x.toLowerCase().split(w).length-1,5);
            }
            if(ok)res.push({a:a,score:score});
          }
          res.sort(function(x,y){return y.score-x.score||(y.a.d<x.a.d?-1:1);});
          res=res.slice(0,50);
          listing.style.display='none';
          if(!res.length){sr.innerHTML='<p>沒有找到符合「'+esc(s)+'」的文章。</p>';return;}
          var h='<p>找到 '+res.length+' 篇：</p><ul class="article-list">';
          for(var m=0;m<res.length;m++){
            var a=res[m].a;
            h+='<li><a href="'+a.u+'.html">'+esc(a.t)+'</a><span class="meta">'+a.d+'</span><p class="excerpt">'+esc(a.x.slice(0,80))+'…</p></li>';
          }
          sr.innerHTML=h+'</ul>';
        };
        if(idx){go();}else{load().then(go);}
      }
    })();
    </script>"""
    group_rows = []
    for group_name, group in TAG_GROUPS:
        chips = "".join(
            f'<a class="tag" href="tag-{n}.html">{n}（{tag_counts[n]}）</a>'
            for n in sorted(group, key=lambda x: -tag_counts.get(x, 0))
            if tag_counts.get(n)
        )
        if chips:
            group_rows.append(f"      <p><strong>{group_name}</strong>　{chips}</p>")
    browse = ('    <div class="browse">\n'
              + f"      <p><strong>分類</strong>　{nav_cats}</p>\n"
              + "\n".join(group_rows) + "\n    </div>")
    (ARTICLES / "index.html").write_text(
        page("文章列表",
             search_ui + "\n" + browse + "\n"
             + listing_page("全部文章", entries) + "\n" + search_js,
             desc="黃彥鈞中醫師全部文章：醫案分享、中醫衛教、課程與進修心得。可搜尋症狀與主題關鍵字。",
             url_path="articles/index.html"),
        encoding="utf-8",
    )

    # 首頁：精選醫案＋最新文章（標籤瀏覽/搜尋統一放文章頁，避免功能重複）
    home_items = listing_items(entries[:5], link_prefix="articles/")
    by_slug = {e["slug"]: e for e in entries}
    featured = [by_slug[s] for s in FEATURED_POSTS if s in by_slug]
    featured_items = listing_items(featured, link_prefix="articles/")
    home_body = f"""    <section class="cover">
      <img src="{COVER}" alt="黃彥鈞 中醫師——{SUBTITLE}" width="2000" height="875">
    </section>

    <section class="hero">
      <h1>治病，也醫人</h1>
      <p>以徒手、針刺與方藥，實踐全人診療的臨床紀錄。</p>
      <p><a class="cta" href="clinic.html">📅 門診時間表・掛號方式</a></p>
    </section>

    <div class="fold-row">
    <details class="home-fold">
      <summary>
        <span class="hf-head"><span class="hf-title">疼痛指南</span><span class="hf-count">{len(CONDITION_PAGES)} 個主題</span></span>
        <span class="hf-note">常見疼痛的成因、容易被誤認的狀況，以及什麼情況需要立刻就醫。</span>
      </summary>
      <div class="fold-body">
      <div class="guide-grid">
{"".join(f'''        <a class="guide-card" href="conditions/{g}">
          <span class="gc-title">{t}</span>
          <span class="gc-desc">{d}</span>
        </a>
''' for g, (t, d) in CONDITION_PAGES.items())}      </div>
      <p class="section-note"><a href="conditions/index.html">查看全部主題 →</a></p>
      </div>
    </details>

    <details class="home-fold">
      <summary>
        <span class="hf-head"><span class="hf-title">精選醫案</span><span class="hf-count">{len(featured)} 篇</span></span>
        <span class="hf-note">從歷年診間紀錄中選出的代表性案例，帶您認識背後的診療思路。</span>
      </summary>
      <div class="fold-body">
      <ul class="article-list">
{featured_items}
      </ul>
      <p class="section-note">想找特定症狀的相關文章？<a href="articles/index.html">到文章頁依症狀搜尋 →</a></p>
      </div>
    </details>
    </div>

    <details class="home-fold">
      <summary>
        <span class="hf-head"><span class="hf-title">形氣之間</span><span class="hf-count">系列專題</span></span>
        <span class="hf-note">解剖與經絡的對話——同一塊肌肉，兩種讀法：重疊在哪裡，分歧在哪裡。</span>
      </summary>
      <div class="fold-body">
      <div class="guide-grid">
        <a class="guide-card" href="atlas/gluteus-medius.html">
          <span class="gc-title">臀中肌 Gluteus Medius</span>
          <span class="gc-desc">走路時撐住骨盆的那條肌肉。它失能時痛在下背與薦髂，而不是它自己。對照足少陽膽經的居髎與環跳。</span>
        </a>
        <a class="guide-card" href="atlas/sternocleidomastoid.html">
          <span class="gc-title">胸鎖乳突肌 Sternocleidomastoid</span>
          <span class="gc-desc">它自己很少喊痛，卻把症狀送到頭、臉、眼窩與耳朵——還會讓人頭暈。對照人迎、水突與天窗，三條陽經並排走一條肌肉。</span>
        </a>
        <a class="guide-card" href="atlas/suboccipitals.html">
          <span class="gc-title">枕下肌群 Suboccipitals</span>
          <span class="gc-desc">顱底最深處的四對小肌肉，頭痛像從眼睛後面來。對照風池與天柱——「目似脫，項如拔」六個字，古人寫了兩次。</span>
        </a>
        <a class="guide-card" href="atlas/upper-trapezius.html">
          <span class="gc-title">上斜方肌 Upper Trapezius</span>
          <span class="gc-desc">最常被按摩的肌肉，緊張型頭痛最主要的來源。對照肩井——「其深不測，如井然」，穴名本身就是一句安全警告。</span>
        </a>
        <a class="guide-card" href="atlas/gluteus-maximus.html">
          <span class="gc-title">臀大肌 Gluteus Maximus</span>
          <span class="gc-desc">全身最大的肌肉，七成力氣用來「穩」而不是「動」。痛不離臀：薦骨、臀溝、尾骨——正是膀胱經「貫臀」的地盤。</span>
        </a>
        <a class="guide-card" href="atlas/masseter.html">
          <span class="gc-title">咬肌 Masseter</span>
          <span class="gc-desc">它把痛送進牙齒、太陽穴，還能在耳朵深處製造低沉的轟鳴。對照頰車——古名「機關」，顳顎關節的古典命名。</span>
        </a>
        <a class="guide-card" href="atlas/quadratus-lumborum.html">
          <span class="gc-title">腰方肌 Quadratus Lumborum</span>
          <span class="gc-desc">下背痛的「鬼牌」——痛在薦髂、臀部與大轉子，源頭卻藏在腰側深處。對照腰眼——那個凹陷，被用 X 光驗證過。</span>
        </a>
        <a class="guide-card" href="atlas/iliopsoas.html">
          <span class="gc-title">髂腰肌 Iliopsoas</span>
          <span class="gc-desc">腹腔深處的「隱藏搗蛋鬼」，下背痛直直一條。對照衝門——用動脈搏動定位，附帶一句與今天一字不差的安全警告。</span>
        </a>
        <a class="guide-card" href="atlas/infraspinatus.html">
          <span class="gc-title">棘下肌 Infraspinatus</span>
          <span class="gc-desc">痛在肩膀前面，源頭在肩胛骨後面。對照天宗——古今按的是同一塊肌肉，但痛的方向，兩張地圖畫反了。</span>
        </a>
        <a class="guide-card" href="atlas/levator-scapulae.html">
          <span class="gc-title">提肩胛肌 Levator Scapulae</span>
          <span class="gc-desc">落枕的人，你叫他看旁邊，他是整個身體轉過去。對照肩外俞——「引項急強，左右不顧」，八個字記下了頭往兩邊都轉不過去。</span>
        </a>
      </div>
      <p class="section-note"><a href="atlas/index.html">進入系列 →</a></p>
      </div>
    </details>

    <details class="home-fold" open>
      <summary>
        <span class="hf-head"><span class="hf-title">最新文章</span><span class="hf-count">共 {len(entries)} 篇</span></span>
      </summary>
      <div class="fold-body">
      <ul class="article-list">
{home_items}
      </ul>
      <p><a href="articles/index.html">查看全部 {len(entries)} 篇文章 →</a></p>
      </div>
    </details>

    <script type="application/ld+json">
    {{
      "@context": "https://schema.org",
      "@graph": [
        {{
          "@type": "WebSite",
          "name": "{SITE_TITLE}",
          "url": "{SITE_URL}/",
          "inLanguage": "zh-Hant",
          "description": "{SUBTITLE}。中醫衛教文章、醫案分享與門診資訊。"
        }},
        {{
          "@type": "Physician",
          "name": "黃彥鈞",
          "alternateName": "中醫師 黃彥鈞",
          "url": "{SITE_URL}/",
          "image": "{SITE_URL}/images/portrait.jpg",
          "medicalSpecialty": ["中醫", "肌筋膜疼痛", "乾針", "徒手治療"],
          "sameAs": ["{FB_URL}", "{IG_URL}"],
          "worksFor": [
            {{"@type": "MedicalClinic", "name": "太初中醫診所", "telephone": "+886-2-2777-5800", "address": {{"@type": "PostalAddress", "streetAddress": "復興北路92號6F-1", "addressLocality": "台北市中山區", "addressCountry": "TW"}}}},
            {{"@type": "MedicalClinic", "name": "東門中醫診所", "telephone": "+886-2-2343-2000", "address": {{"@type": "PostalAddress", "streetAddress": "連雲街81號2樓", "addressLocality": "台北市中正區", "addressCountry": "TW"}}}}
          ]
        }}
      ]
    }}
    </script>"""
    (SITE / "index.html").write_text(
        page("首頁", home_body, css_prefix="", current="index",
             desc=f"{SITE_TITLE}個人網站：{SUBTITLE}。中醫衛教文章、醫案分享與門診資訊。",
             url_path=""),
        encoding="utf-8",
    )

    # 404（GitHub Pages 會對任何路徑套用，連結需用根絕對路徑）
    (SITE / "404.html").write_text(f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>找不到頁面｜{SITE_TITLE}</title>
  <link rel="icon" type="image/svg+xml" href="/favicon.svg">
  <link rel="stylesheet" href="/css/fonts.css">
  <link rel="stylesheet" href="/css/style.css">
</head>
<body>
  <header class="site-header">
    <h1 class="site-title"><a href="/">{SITE_TITLE}</a></h1>
    <p class="site-subtitle">{SUBTITLE}</p>
  </header>
  <main style="text-align:center">
    <h1>🌿 找不到這個頁面</h1>
    <p>網址可能打錯了，或這篇文章已移除。</p>
    <p><a class="cta" href="/">回首頁</a>　<a class="cta" href="/articles/index.html">看全部文章</a></p>
  </main>
  <footer class="site-footer"><p>{COPYRIGHT}</p></footer>
</body>
</html>
""", encoding="utf-8")

    # RSS（最新 20 篇）
    rss_items = []
    for e in entries[:20]:
        rss_items.append(f"""    <item>
      <title>{html.escape(e['title'])}</title>
      <link>{SITE_URL}/articles/{e['slug']}.html</link>
      <guid>{SITE_URL}/articles/{e['slug']}.html</guid>
      <pubDate>{datetime.datetime.fromisoformat(e['date']).strftime('%a, %d %b %Y')} 00:00:00 +0800</pubDate>
      <description>{html.escape(e['excerpt'])}</description>
    </item>""")
    (SITE / "feed.xml").write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>{SITE_TITLE}</title>
    <link>{SITE_URL}/</link>
    <description>{SUBTITLE}——中醫衛教、醫案分享與課程心得</description>
    <language>zh-Hant</language>
{chr(10).join(rss_items)}
  </channel>
</rss>
""", encoding="utf-8")

    # sitemap.xml（含 lastmod）＋robots.txt
    def url_tag(loc, lastmod):
        return f"  <url><loc>{html.escape(loc)}</loc><lastmod>{lastmod}</lastmod></url>"

    # ⚠️ 靜態頁與疼痛指南的 lastmod 不可用「最新文章日期」——那會讓 7/31 才改過的
    #    指南對外宣告成 7/26，Google 因此沒有理由回來重爬（2026-08-05 查出的真因）。
    #    改為比對內容雜湊：內容真的變了才更新日期，否則沿用上次的日期。
    #    雜湊範圍＝<title>＋meta description＋<main>（2026-08-10 擴充：SEO 補強只改
    #    head 的 title/description，原本只雜湊 <main> 會讓 lastmod 不動、Google 不重爬）。
    #    不雜湊整個 head 是為了讓 CSS 版本號、導覽列等全站性改動不會誤觸發。
    def _main_hash(fp):
        try:
            t = fp.read_text(encoding="utf-8")
        except OSError:
            return None
        m = re.search(r"<main>(.*?)</main>", t, re.S)
        ti = re.search(r"<title>(.*?)</title>", t, re.S)
        d = re.search(r'<meta name="description" content="([^"]*)"', t)
        key = "\n".join([ti.group(1) if ti else "", d.group(1) if d else "",
                         m.group(1) if m else t])
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]

    def _lastmods(rels, today):
        cache = {}
        if LASTMOD_CACHE.exists():
            try:
                cache = json.loads(LASTMOD_CACHE.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                cache = {}
        out = {}
        for rel in rels:
            h = _main_hash(SITE / (rel or "index.html"))
            prev = cache.get(rel)
            if h and prev and prev.get("hash") == h:
                out[rel] = prev["date"]
            else:
                out[rel] = today
            if h:
                cache[rel] = {"hash": h, "date": out[rel]}
        LASTMOD_CACHE.write_text(
            json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        return out

    # ── 拾初學苑：總覽頁＋各課程報名頁（資料來源 SHICHU_COURSES）──
    shichu_dir = SITE / "shichu"
    shichu_dir.mkdir(exist_ok=True)
    shichu_noindex = "" if SHICHU_LIVE else '\n  <meta name="robots" content="noindex">'

    def shichu_cta(c):
        dot, label, btn = SHICHU_STATUS[c["status"]]
        parts = [f'<p class="course-kicker">{dot} {label}</p>',
                 f'<p class="course-title">{html.escape(c["title"])}</p>',
                 f'<p>📅 {html.escape(c["dates"])}<br>📍 {html.escape(c["place"])}<br>👥 {html.escape(c["capacity"])}</p>']
        if c["status"] == "open" and c.get("form"):
            parts.append(f'<p><a class="cta" href="{c["form"]}" target="_blank" rel="noopener">{btn}</a>\n'
                         f'      <a class="cta line" href="{SHICHU_LINE}" target="_blank" rel="noopener">💬 拾初官方 LINE 洽詢</a></p>')
        elif btn:
            parts.append(f'<p><a class="cta" href="{c.get("form") or SHICHU_NOTIFY_FORM}" target="_blank" rel="noopener">{btn}</a>\n'
                         f'      <a class="cta line" href="{SHICHU_LINE}" target="_blank" rel="noopener">💬 拾初官方 LINE 洽詢</a></p>')
        if c.get("note"):
            parts.append(f'<p class="section-note">{html.escape(c["note"])}</p>')
        return '<div class="cta-box">\n      ' + "\n      ".join(parts) + "\n    </div>"

    shichu_steps = ("""    <h2>報名流程</h2>
    <ol>
      <li>填寫報名表單（名額依報名與完成匯款順序確認）</li>
      <li>加入 <a href="%s" target="_blank" rel="noopener">拾初官方 LINE</a>，私訊小編核對匯款資訊</li>
      <li>完成匯款後，由小編確認並保留名額，開課前統一寄送行前通知</li>
    </ol>""" % SHICHU_LINE)

    for c in SHICHU_COURSES:
        dot, label, _ = SHICHU_STATUS[c["status"]]
        cbody = (f'<nav class="breadcrumb"><a href="../index.html">首頁</a> › '
                 f'<a href="index.html">拾初學苑</a> › <span>{html.escape(c["title"])}</span></nav>\n\n'
                 f'    <p class="atlas-kicker">拾初學苑・{html.escape(c["kicker"])}</p>\n'
                 f'    <h1>{html.escape(c["title"])}</h1>\n'
                 f'    <p class="atlas-lede">{html.escape(c["blurb"])}</p>\n\n'
                 f'    {shichu_cta(c)}\n\n    {c["body"]}\n'
                 f'    <h2>適合對象</h2>\n    <p>{html.escape(c["audience"])}</p>\n'
                 + (f"\n{shichu_steps}\n" if c["status"] == "open" else "")
                 + f'\n    <p class="section-note">想收到下一次的開課通知？'
                 f'<a href="{SHICHU_NOTIFY_FORM}" target="_blank" rel="noopener">登記開課通知</a>，'
                 f'或追蹤 <a href="{FB_URL}" target="_blank" rel="noopener">Facebook 粉絲專頁</a>。</p>')
        (shichu_dir / f"{c['slug']}.html").write_text(
            page(f"{c['title']}｜{label}", cbody, css_prefix="../", current="courses",
                 desc=f"{c['blurb']}（{label}）{c['dates']}。拾初學苑課程報名資訊。",
                 url_path=f"shichu/{c['slug']}.html", extra_head=shichu_noindex),
            encoding="utf-8")

    def shichu_cards(courses):
        out = []
        for c in courses:
            dot, label, _ = SHICHU_STATUS[c["status"]]
            out.append(f'      <a class="guide-card" href="{c["slug"]}.html">\n'
                       f'        <span class="gc-title">{dot} {html.escape(c["title"])}｜{label}</span>\n'
                       f'        <span class="gc-desc">{html.escape(c["blurb"])}</span>\n      </a>')
        return '    <div class="guide-grid">\n' + "\n".join(out) + "\n    </div>"

    sec = []
    active = [c for c in SHICHU_COURSES if c["status"] in ("open", "waitlist", "full")]
    planning = [c for c in SHICHU_COURSES if c["status"] == "planning"]
    closed = [c for c in SHICHU_COURSES if c["status"] == "closed"]
    if active:
        sec.append("    <h2>開放報名</h2>\n" + shichu_cards(active))
    if planning:
        sec.append("    <h2>籌備中</h2>\n" + shichu_cards(planning))
    if closed:
        sec.append("    <h2>已結課</h2>\n" + shichu_cards(closed))
    ibody = ('<p class="atlas-kicker">課程報名入口</p>\n'
             '    <h1>拾初學苑</h1>\n'
             '    <p class="atlas-lede">「拾古今樞，返樸如初，回歸醫者初心。」</p>\n'
             '    <p>拾初是黃彥鈞醫師創立的中醫針傷教育品牌。從親自任教的表面解剖觸診工作坊出發，'
             '陸續邀請各領域的醫師講師開課，把扎實的解剖、觸診與臨床思路，一門一門傳給同道。'
             '課程的報名與開課資訊，都集中在這一頁。</p>\n'
             '    <div class="notice">課程對象為中醫師、醫學生與醫療專業人員；各課程時間、費用與退費辦法，以該課程報名表單公告為準。</div>\n\n'
             + "\n\n".join(sec)
             + f'\n\n    <div class="cta-box">\n      <p>還沒有想報的梯次？留下聯絡方式，開新課第一時間通知你。</p>\n'
             f'      <p><a class="cta" href="{SHICHU_NOTIFY_FORM}" target="_blank" rel="noopener">📩 登記開課通知</a>\n'
             f'      <a class="cta line" href="{SHICHU_LINE}" target="_blank" rel="noopener">💬 拾初官方 LINE</a></p>\n    </div>\n'
             '    <p class="section-note">想了解課程理念與歷屆現場紀錄，請見<a href="../courses.html">教學與工作坊</a>。</p>')
    (shichu_dir / "index.html").write_text(
        page("拾初學苑｜課程報名", ibody, css_prefix="../", current="courses",
             desc="拾初學苑課程報名入口：表面解剖觸診與針傷臨床應用工作坊等課程的開課梯次、報名方式與開課通知登記。",
             url_path="shichu/index.html", extra_head=shichu_noindex),
        encoding="utf-8")

    static_rels = ["", "articles/index.html", "services.html", "faq.html", "courses.html",
                   "clinic.html", "about.html", "network.html", "privacy.html",
                   "dgsa-directory.html",
                   "atlas/index.html", "atlas/gluteus-medius.html",
                   "atlas/sternocleidomastoid.html", "atlas/suboccipitals.html",
                   "atlas/upper-trapezius.html", "atlas/gluteus-maximus.html",
                   "atlas/masseter.html", "atlas/quadratus-lumborum.html", "atlas/iliopsoas.html", "atlas/infraspinatus.html",
                   "atlas/levator-scapulae.html",
                   "conditions/index.html"] + [f"conditions/{g}" for g in CONDITION_PAGES]
    if SHICHU_LIVE:
        static_rels += ["shichu/index.html"] + [f"shichu/{c['slug']}.html" for c in SHICHU_COURSES]
    lm = _lastmods(static_rels, datetime.date.today().isoformat())

    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for p in static_rels:
        sitemap.append(url_tag(f"{SITE_URL}/{p}", lm[p]))
    for e in entries:
        sitemap.append(url_tag(f"{SITE_URL}/articles/{e['slug']}.html", e["date"]))
    for n in cat_names:
        if cat_counts[n]:
            sub = [e["date"] for e in entries
                   if n in [e["category"]] + EXTRA_CATEGORIES.get(e["slug"], [])]
            sitemap.append(url_tag(f"{SITE_URL}/articles/cat-{n}.html", max(sub)))
    for n, c in tag_counts.items():
        if c:
            sub = [e["date"] for e in entries if n in e["tags"]]
            sitemap.append(url_tag(f"{SITE_URL}/articles/tag-{n}.html", max(sub)))
    sitemap.append("</urlset>")
    (SITE / "sitemap.xml").write_text("\n".join(sitemap), encoding="utf-8")
    (SITE / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8"
    )

    # 靜態頁的 CSS 連結同步帶上版本號
    static_names = ["about.html", "clinic.html", "services.html", "faq.html",
                    "courses.html", "privacy.html", "network.html", "dgsa-directory.html",
                    "conditions/index.html",
                    "atlas/index.html", "atlas/gluteus-medius.html",
                    "atlas/sternocleidomastoid.html", "atlas/suboccipitals.html",
                    "atlas/upper-trapezius.html", "atlas/gluteus-maximus.html",
                    "atlas/masseter.html", "atlas/quadratus-lumborum.html", "atlas/iliopsoas.html", "atlas/infraspinatus.html",
                    "atlas/levator-scapulae.html"] \
        + [f"conditions/{g}" for g in CONDITION_PAGES]
    for name in static_names:
        fp = SITE / name
        if fp.exists():
            s = fp.read_text(encoding="utf-8")
            s2 = re.sub(r"css/style\.css(\?v=[a-f0-9]+)?", f"css/style.css?v={CSS_V}", s)
            # 疼痛指南總覽的篇數自動同步（新增主題頁時不必手動改）
            s2 = re.sub(r"(<span data-guide-count>)\d+(</span>)",
                        rf"\g<1>{len(CONDITION_PAGES)}\g<2>", s2)
            if s2 != s:
                fp.write_text(s2, encoding="utf-8")

    # 防呆：靜態頁連到的分類/標籤頁必須真的存在（標籤無文章時不會產生頁面）
    from urllib.parse import unquote
    for name in ["index.html", "services.html", "faq.html", "clinic.html", "about.html", "courses.html", "privacy.html", "network.html", "dgsa-directory.html",
                 "atlas/index.html", "atlas/gluteus-medius.html",
                 "atlas/sternocleidomastoid.html", "atlas/suboccipitals.html",
                 "atlas/upper-trapezius.html", "atlas/gluteus-maximus.html",
                 "atlas/masseter.html", "atlas/quadratus-lumborum.html", "atlas/iliopsoas.html", "atlas/infraspinatus.html",
                 "atlas/levator-scapulae.html"]:
        fp = SITE / name
        if not fp.exists():
            continue
        for href in re.findall(r'href="articles/((?:tag|cat)-[^"]+\.html)"',
                               fp.read_text(encoding="utf-8")):
            if not (ARTICLES / unquote(href)).exists():
                print(f"⚠ 斷鏈警告：{name} → articles/{href} 不存在")

    if entries:
        e0 = entries[0]
        print(f"最新文章FB分享連結：{SITE_URL}/articles/{e0['slug']}.html"
              f"?utm_source=facebook&utm_medium=social&utm_campaign={e0['slug']}")
    print(f"文章數：{len(entries)}（略過 {skipped} 篇）")
    print(f"本次新壓縮圖片：{compressed} 張")
    print("分類：", {k: v for k, v in cat_counts.items()})
    print(f"媒體檔：{len(list(MEDIA_OUT.iterdir()))} 個")


if __name__ == "__main__":
    main()

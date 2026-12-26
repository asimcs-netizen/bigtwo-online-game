#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
台灣大老二：超級英雄爆笑對戰版 (Superhero Big Two Arena)
支援單人 AI 英雄對戰與多人即時房間連線、飛牌桌面動畫、智慧提示、台灣計分加倍規則與趣味嗆聲系統。
"""

import argparse
import itertools
import json
import random
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ASSETS_ICONS_DIR = Path(__file__).resolve().parent / "assets" / "icons"

# ==========================================
# 1. 撲克牌規則引擎模組 (Rules Engine)
# ==========================================

# 牌面點數對應數值 (3 最小, 2 最大)
RANK_MAP = {
    '3': 1, '4': 2, '5': 3, '6': 4, '7': 5, '8': 6, '9': 7, '10': 8,
    'J': 9, 'Q': 10, 'K': 11, 'A': 12, '2': 13
}

# 花色對應數值 (梅花 C < 方塊 D < 紅心 H < 黑桃 S)
SUIT_MAP = {
    'C': 1, 'D': 2, 'H': 3, 'S': 4
}

HAND_TYPE_LABELS = {
    "single": "單張",
    "pair": "對子",
    "straight": "順子",
    "full_house": "葫蘆",
    "four_of_a_kind": "鐵支",
    "straight_flush": "同花順",
    "dragon": "一條龍",
}

# 台灣大老二合法順子點數組合 (共 10 種)
VALID_STRAIGHT_PATTERNS = [
    ('A', '2', '3', '4', '5'),   # 最小順 (比 5 花色)
    ('3', '4', '5', '6', '7'),
    ('4', '5', '6', '7', '8'),
    ('5', '6', '7', '8', '9'),
    ('6', '7', '8', '9', '10'),
    ('7', '8', '9', '10', 'J'),
    ('8', '9', '10', 'J', 'Q'),
    ('9', '10', 'J', 'Q', 'K'),
    ('10', 'J', 'Q', 'K', 'A'),
    ('2', '3', '4', '5', '6'),   # 最大順 (含 2-6，比 2 花色)
]

# ==========================================
# 超級英雄與爆笑橘貓角色台詞庫（對應 assets/icons/*.webp）
# ==========================================

HERO_ROSTER = {
    "superman": {
        "id": "superman",
        "name": "超人克拉克",
        "title": "氪星牌神",
        "color": "#3b82f6",
        "quotes": {
            "play_normal": ["這張牌比氪星鋼鐵還硬！", "內褲外穿，出牌不凡！", "正義的一張牌！"],
            "play_combo": ["看我的超音速五張連擊！", "正義聯盟認證的黃金組合！"],
            "play_big": ["熱視線全開！！通通給我坐下！🔥", "氪星老二鎮場，地球由我守護！"],
            "pass": ["先飛去外太空巡邏一圈，Pass！", "讓你們三秒鐘，這手我過！"],
            "alert": ["🚨 我要光速衝線啦！誰敢擋我！"],
            "win": ["🏆 拯救世界順便贏走整桌分數，太輕鬆啦！"],
        },
    },
    "batman": {
        "id": "batman",
        "name": "蝙蝠俠老布",
        "title": "高譚暗夜賭王",
        "color": "#eab308",
        "quotes": {
            "play_normal": ["Because I'm Batman. 🦇", "暗夜出擊，剛好壓過你。", "這都在蝙蝠電腦的計算之中。"],
            "play_combo": ["韋恩企業贊助的豪華五張牌！", "高譚市最強戰術連擊！"],
            "play_big": ["鈔能力發動！！蝙蝠重裝轟炸！💥", "感受暗夜的恐懼吧——老二登場！"],
            "pass": ["我不是打不過... 這叫暗中觀察。", "阿福泡好下午茶了，這手先 Pass。"],
            "alert": ["🚨 蝙蝠探照燈亮了，下一手收工！"],
            "win": ["🏆 我的超能力是什麼？就是牌比你大（還有很有錢）。"],
        },
    },
    "wonder": {
        "id": "wonder",
        "name": "神力女超人",
        "title": "亞馬遜戰神",
        "color": "#ef4444",
        "quotes": {
            "play_normal": ["真言套索說：你壓不過這張！✨", "天堂島皇家牌技！", "看招！神力出擊！"],
            "play_combo": ["亞馬遜戰陣・五連進擊！", "女神降臨，華麗牌型登場！"],
            "play_big": ["神力護腕衝擊波！！全場退散！⚡", "王牌老二在此，誰敢造次！"],
            "pass": ["優雅轉身，這回合先讓給你～", "戰神從不隨便出手，Pass！"],
            "alert": ["🚨 勝利號角響起，只剩最後一步！"],
            "win": ["🏆 女神降臨，全場臣服！承讓囉～"],
        },
    },
    "flash": {
        "id": "flash",
        "name": "閃電快手巴里",
        "title": "神速力快手",
        "color": "#f97316",
        "quotes": {
            "play_normal": ["神速力出牌！0.001 秒搞定！⚡", "看到殘影了嗎？牌已經在桌上囉！", "天下武功，唯快不破！"],
            "play_combo": ["超光速五連殘影擊！⚡⚡", "一口氣甩出五張，減重加速！"],
            "play_big": ["神速力雷霆轟炸！！誰都追不上！⚡", "光速老二直接封門！"],
            "pass": ["跑太快衝過頭了，先 Pass 一圈！🏃", "喝口能量飲休息一回合，Pass！"],
            "alert": ["🚨 終點線就在眼前，神速衝刺！"],
            "win": ["🏆 你們還在整牌，我已經衝過終點線啦！"],
        },
    },
    "archer": {
        "id": "archer",
        "name": "綠箭神射手",
        "title": "百步穿楊牌俠",
        "color": "#22c55e",
        "quotes": {
            "play_normal": ["正中紅心！這張剛剛好壓你！🏹", "狙擊鎖定，絕不失手！", "看箭！穩穩收下牌權！"],
            "play_combo": ["連珠五箭齊發！！🎯", "森林遊俠的完美五連擊！"],
            "play_big": ["爆裂箭發射！！炸翻整張牌桌！💥", "王牌穿雲箭，全場給我讓路！"],
            "pass": ["先拉弓瞄準下一輪，這手 Pass。", "省支箭留給大傢伙，我過！"],
            "alert": ["🚨 最後一箭已上弦，準備收尾！"],
            "win": ["🏆 百發百中，這局分數我全部射下來囉！"],
        },
    },
    "knight": {
        "id": "knight",
        "name": "鐵甲聖盾騎",
        "title": "不屈銅牆鐵壁",
        "color": "#60a5fa",
        "quotes": {
            "play_normal": ["堅如磐石！你休想過我這關！🛡️", "騎士精神：堂堂正正壓過你！", "舉盾迎擊！"],
            "play_combo": ["重裝騎兵五連衝鋒！！⚔️", "銅牆鐵壁牌陣登場！"],
            "play_big": ["聖盾重擊！！大老二鎮守城門！💥", "鐵壁反攻，通通給我坐好！"],
            "pass": ["舉盾防禦，這回合先觀望！", "騎士懂得蓄力，先 Pass！"],
            "alert": ["🚨 騎士衝鋒號響起，終局將至！"],
            "win": ["🏆 榮耀歸於騎士團！這局完美守勝！"],
        },
    },
    "mage": {
        "id": "mage",
        "name": "奧術大法師",
        "title": "預言算牌宗師",
        "color": "#a855f7",
        "quotes": {
            "play_normal": ["水晶球早就預見我會出這張！🔮", "奧術秘法・精準壓制！", "這就是魔法的力量～"],
            "play_combo": ["五重元素法陣展開！！✨", "大法師的華麗五張詠唱！"],
            "play_big": ["禁咒發動！！天雷地火轟炸桌面！⚡", "老二魔杖一揮，全場靜默！"],
            "pass": ["魔力回充中... 先 Pass 一回合。", "這手不值得浪費魔力，過！"],
            "alert": ["🚨 終極詠唱完成，下一回合結束戰鬥！"],
            "win": ["🏆 算牌如算命，一切都在法師的預言之中！"],
        },
    },
    "paladin": {
        "id": "paladin",
        "name": "聖光大天使",
        "title": "天界降臨戰神",
        "color": "#facc15",
        "quotes": {
            "play_normal": ["聖光裁決！這張由天界批准！👼", "羽翼展開，壓制全場！", "光明正大的一手牌！"],
            "play_combo": ["天界審判・五張聖光連擊！✨", "天使降臨的完美牌組！"],
            "play_big": ["聖光大爆炸！！淨化整張賭桌！🌟", "天界王牌老二降臨！"],
            "pass": ["慈悲為懷，這回合先讓你過！", "收起羽翼歇息片刻，Pass！"],
            "alert": ["🚨 聖光已照耀終點線，勝利在望！"],
            "win": ["🏆 聖光庇佑！這局勝利歸於光明！"],
        },
    },
    "cat_garen": {
        "id": "cat_garen",
        "name": "橘貓蓋倫",
        "title": "德瑪西亞巨劍喵",
        "color": "#f59e0b",
        "quotes": {
            "play_normal": ["喵瑪西亞！！這張大牌送你！🐱⚔️", "本喵舉劍壓場，誰敢不服！", "罐罐拿來，牌先放下！"],
            "play_combo": ["橘貓大風車・五張轉轉轉！🌪️", "德瑪西亞喵星五連斬！"],
            "play_big": ["正義喵劍從天而降！！大老二劈下去！💥", "本喵開大啦！全場交出小魚乾！"],
            "pass": ["先蹲草叢喘口氣，這手 Pass 喵～", "本喵先舔一下毛，你們繼續！"],
            "alert": ["🚨 喵嗚！只剩最後兩張，罐罐是我的啦！"],
            "win": ["🏆 喵瑪西亞萬歲！！今晚加餐十個罐罐！"],
        },
    },
    "cat_lee_sin": {
        "id": "cat_lee_sin",
        "name": "橘貓李星",
        "title": "氣功盲僧飛踢喵",
        "color": "#ea580c",
        "quotes": {
            "play_normal": ["一庫喵！閉著眼睛都能壓你！🥋", "雙爪聚氣，精準出牌！", "聽聲辨牌，輕鬆拿捏！"],
            "play_combo": ["神龍擺尾五連踢！！🔥", "氣功橘貓的五張必殺技！"],
            "play_big": ["一庫！！神龍擺尾把整桌踢飛！💥", "氣功大老二，接我一記肉球掌！"],
            "pass": ["打坐冥想中... 這手先 Pass 喵。", "心靜自然贏，先讓你們打！"],
            "alert": ["🚨 氣功已達顛峰，準備一腳收尾！"],
            "win": ["🏆 盲打照樣第一名！肉球無敵喵！"],
        },
    },
    "cat_teemo": {
        "id": "cat_teemo",
        "name": "橘貓提摩",
        "title": "毒蘑菇吹箭喵",
        "color": "#84cc16",
        "quotes": {
            "play_normal": ["提摩隊長前來壓牌！噗咻！🍄", "小心桌面有本喵埋的蘑菇喔～", "嘻嘻，剛好大你一點點！"],
            "play_combo": ["蘑菇地雷陣・五張連爆！🍄💥", "斥候橘貓的偷襲五連發！"],
            "play_big": ["超級毒蘑菇炸彈！！全場中招啦！💣", "吹箭老二命中！哈哈哈哈！"],
            "pass": ["原地隱身術～你們看不到我，Pass！", "躲草叢種個蘑菇先，過牌！"],
            "alert": ["🚨 隊長要衝線啦！誰踩到蘑菇就完了！"],
            "win": ["🏆 提摩隊長大獲全勝！笑到最後才是贏家喵！"],
        },
    },
    "cat_royal_knight": {
        "id": "cat_royal_knight",
        "name": "皇家騎士貓",
        "title": "閃亮大眼守衛喵",
        "color": "#38bdf8",
        "quotes": {
            "play_normal": ["拜託讓我過嘛～（默默壓你一張）🥺✨", "皇家小貓出擊！閃亮亮！", "用可愛征服這張牌桌！"],
            "play_combo": ["皇家閃亮五張連擊！！✨🐾", "本喵認真起來可是很可怕的！"],
            "play_big": ["水汪汪大眼暴擊！！王牌老二登場！💥", "皇家聖劍發光啦！通通投降！"],
            "pass": ["嗚嗚這手太大了，小貓先 Pass～🥺", "乖乖坐好等下一輪喵！"],
            "alert": ["🚨 眼睛發亮了！本喵要贏啦！"],
            "win": ["🏆 可愛就是正義！謝謝各位讓本喵贏走分數～"],
        },
    },
    "cat_monk": {
        "id": "cat_monk",
        "name": "功夫武僧貓",
        "title": "如來神掌橘貓",
        "color": "#fb923c",
        "quotes": {
            "play_normal": ["阿彌陀佛，施主這張牌我收下了！🙏", "肉球神掌・輕輕壓過！", "施主別急，看本喵出招！"],
            "play_combo": ["十八銅貓陣・五張連發！✨", "功夫橘貓的圓滿五連掌！"],
            "play_big": ["如來肉球神掌！！轟炸全場！💥", "金剛大老二護體，誰能撼動！"],
            "pass": ["善哉善哉，這回合讓予施主～", "運氣調息，先 Pass 一手！"],
            "alert": ["🚨 功德圓滿在即，只差最後一手！"],
            "win": ["🏆 善哉！承讓各位施主，分數化緣成功！"],
        },
    },
    "cat_scout_ranger": {
        "id": "cat_scout_ranger",
        "name": "斥候巡林貓",
        "title": "偵查算牌小橘貓",
        "color": "#10b981",
        "quotes": {
            "play_normal": ["望遠鏡看穿你的手牌啦！🔭", "本喵情報顯示：這張穩壓！", "輕裝上陣，輕鬆出牌！"],
            "play_combo": ["森林奇襲・五張大豐收！🎒", "巡林小隊完美五連擊！"],
            "play_big": ["空投王牌補給！！大老二轟炸！💥", "情報全對！這手直接封門！"],
            "pass": ["先記個筆記，這手暫時 Pass！", "風向不對，先撤退觀察一下喵！"],
            "alert": ["🚨 偵查完畢！本喵準備直接衝終點！"],
            "win": ["🏆 情報戰大勝！本喵的算牌筆記從不出錯！"],
        },
    },
}

TAUNT_PRESETS = {
    "bring_it": "🦸 氪星神牌在手，放馬過來吧！",
    "rich_bomb": "🦇 小心囉～我的鐵支已經飢渴難耐了！",
    "mercy": "😱 各位英雄手下留情，留口湯喝啊！",
    "hurry": "⚡ 神速力催促中：快點出牌啦～花兒都謝了！",
    "thanks": "🃏 哈哈哈謝謝大家過牌送溫暖！",
    "siren": "🚨 全場拉警報！誰有老二快拿出來擋！",
}


def _parse_card(card: str) -> tuple[str, str]:
    """安全解析單張撲克牌字串，回傳 (rank, suit)，若不合法回傳 ('', '')"""
    if not isinstance(card, str):
        return ("", "")
    c = card.strip().upper()
    if len(c) < 2 or len(c) > 3:
        return ("", "")
    rank, suit = c[:-1], c[-1]
    if rank not in RANK_MAP or suit not in SUIT_MAP:
        return ("", "")
    return (rank, suit)


def card_value(card: str) -> tuple[int, int]:
    """計算單張牌的權重 (rank_val, suit_val)"""
    rank, suit = _parse_card(card)
    if not rank or not suit:
        return (0, 0)
    return (RANK_MAP[rank], SUIT_MAP[suit])


def _check_straight_key(norm_cards: list[str]) -> tuple | None:
    """
    檢查 5 張牌是否為台灣大老二合法順子：
    - A-2-3-4-5 為最小順子 -> key ((0, suit_of_5),)
    - 3-4-5-6-7 .. 10-J-Q-K-A -> key ((RANK_MAP[max_rank], suit_of_max),)
    - 2-3-4-5-6 為最大順子 -> key ((13, suit_of_2),)
    不允許 J-Q-K-A-2、Q-K-A-2-3、K-A-2-3-4 等跨斷順。
    """
    if len(norm_cards) != 5:
        return None
    parsed = [_parse_card(c) for c in norm_cards]
    ranks_set = {p[0] for p in parsed}
    if len(ranks_set) != 5:
        return None

    card_by_rank = {p[0]: c for c, p in zip(norm_cards, parsed)}

    if ranks_set == {'A', '2', '3', '4', '5'}:
        five_suit = _parse_card(card_by_rank['5'])[1]
        return ((0, SUIT_MAP[five_suit]),)

    if ranks_set == {'2', '3', '4', '5', '6'}:
        two_suit = _parse_card(card_by_rank['2'])[1]
        return ((13, SUIT_MAP[two_suit]),)

    if '2' not in ranks_set:
        sv = sorted(RANK_MAP[r] for r in ranks_set)
        if sv[-1] - sv[0] == 4:
            max_c = max(norm_cards, key=card_value)
            return (card_value(max_c),)

    return None


def classify_hand(cards: list[str]) -> tuple[str, tuple]:
    """
    辨識牌型並回傳 (hand_type, sort_key)。
    支援：single, pair, straight, full_house, four_of_a_kind, straight_flush, dragon (13張一條龍)
    """
    if not cards or not isinstance(cards, list):
        return ("", ())

    norm = []
    parsed = []
    for raw in cards:
        r, s = _parse_card(raw)
        if not r or not s:
            return ("", ())
        norm.append(f"{r}{s}")
        parsed.append((r, s))

    # 防止重複牌號作弊或誤傳
    if len(set(norm)) != len(norm):
        return ("", ())

    n = len(norm)
    ranks = [p[0] for p in parsed]
    suits = [p[1] for p in parsed]

    rank_counts = {}
    for r in ranks:
        rank_counts[r] = rank_counts.get(r, 0) + 1

    # 1. 單張
    if n == 1:
        return ("single", (card_value(norm[0]),))

    # 2. 對子
    if n == 2:
        if len(rank_counts) == 1:
            max_c = max(norm, key=card_value)
            return ("pair", (card_value(max_c),))
        return ("", ())

    # 3. 五張牌型檢查
    if n == 5:
        is_flush = (len(set(suits)) == 1)
        straight_key = _check_straight_key(norm)

        # 同花順
        if straight_key is not None and is_flush:
            return ("straight_flush", straight_key)

        # 鐵支 (4+1) 與 葫蘆 (3+2)
        if len(rank_counts) == 2:
            counts_val = sorted(rank_counts.values())
            if counts_val == [1, 4]:
                quad_rank = [r for r, cnt in rank_counts.items() if cnt == 4][0]
                quad_cards = [c for c in norm if _parse_card(c)[0] == quad_rank]
                max_quad = max(quad_cards, key=card_value)
                return ("four_of_a_kind", (card_value(max_quad),))

            if counts_val == [2, 3]:
                trip_rank = [r for r, cnt in rank_counts.items() if cnt == 3][0]
                trip_cards = [c for c in norm if _parse_card(c)[0] == trip_rank]
                max_trip = max(trip_cards, key=card_value)
                return ("full_house", (card_value(max_trip),))

        # 一般順子
        if straight_key is not None:
            return ("straight", straight_key)

    # 4. 傳說牌型：一條龍 (13 張 3~2 各一張)
    if n == 13 and len(rank_counts) == 13:
        max_c = max(norm, key=card_value)
        return ("dragon", (card_value(max_c),))

    return ("", ())


def can_beat(play_cards: list[str], table_cards: list[str] | None) -> bool:
    """驗證 play_cards 是否能壓過 table_cards"""
    p_type, p_key = classify_hand(play_cards)
    if not p_type:
        return False

    if not table_cards:
        return True

    t_type, t_key = classify_hand(table_cards)
    if not t_type:
        return False

    hierarchy = {
        "single": 1,
        "pair": 2,
        "straight": 3,
        "full_house": 4,
        "four_of_a_kind": 5,
        "straight_flush": 6,
        "dragon": 7,
    }

    p_rank_h = hierarchy.get(p_type, 0)
    t_rank_h = hierarchy.get(t_type, 0)

    # 一條龍無敵
    if p_type == "dragon":
        return t_type != "dragon" or p_key > t_key

    # 張數不同時，僅允許怪物牌 (鐵支 / 同花順) 壓過單張、對子或較低階牌型
    if len(play_cards) != len(table_cards):
        if p_type in ("four_of_a_kind", "straight_flush") and t_type in ("single", "pair"):
            return True
        return False

    if p_rank_h > t_rank_h:
        return True
    elif p_rank_h < t_rank_h:
        return False
    else:
        return p_key > t_key


def find_valid_plays(
    hand: list[str],
    table_cards: list[str] | None = None,
    must_include_3c: bool = False,
) -> list[list[str]]:
    """
    從手牌中搜尋可合法打出的候選牌組（支援單張、對子、順子、葫蘆、鐵支、同花順、一條龍）。
    供智慧 AI 與玩家「提示出牌」共用。
    """
    sorted_hand = sorted([c.strip().upper() for c in hand], key=card_value)
    if not sorted_hand:
        return []

    by_rank: dict[str, list[str]] = {}
    by_suit: dict[str, dict[str, str]] = {'C': {}, 'D': {}, 'H': {}, 'S': {}}
    for c in sorted_hand:
        r, s = _parse_card(c)
        if r and s:
            by_rank.setdefault(r, []).append(c)
            by_suit[s][r] = c

    ordered_ranks = sorted(by_rank.keys(), key=lambda r: RANK_MAP[r])
    candidates: list[list[str]] = []

    # 0. 一條龍檢查
    if len(sorted_hand) == 13 and len(by_rank) == 13:
        candidates.append(sorted_hand[:])

    # 1. 單張
    singles = [[c] for c in sorted_hand]

    # 2. 對子 (包含同點數不同花色配對，優先保留最小配對與含最大花色配對)
    pairs: list[list[str]] = []
    for r in ordered_ranks:
        rcards = by_rank[r]
        if len(rcards) >= 2:
            for comb in itertools.combinations(rcards, 2):
                pairs.append(list(comb))
    pairs.sort(key=lambda p: classify_hand(p)[1])

    # 3. 順子 & 同花順
    straights: list[list[str]] = []
    straight_flushes: list[list[str]] = []
    for pat in VALID_STRAIGHT_PATTERNS:
        if all(r in by_rank for r in pat):
            # 檢查同花順
            for s in ('C', 'D', 'H', 'S'):
                if all(r in by_suit[s] for r in pat):
                    sf = sorted([by_suit[s][r] for r in pat], key=card_value)
                    straight_flushes.append(sf)

            # 一般順子：優先挑張數最少 (不拆三條/鐵支) 的花色；同時提供決勝牌最高花色版本
            low_pick = []
            high_pick = []
            key_rank = '5' if set(pat) == {'A', '2', '3', '4', '5'} else ('2' if set(pat) == {'2', '3', '4', '5', '6'} else pat[-1])
            for r in pat:
                rcards = by_rank[r]
                if must_include_3c and r == '3' and '3C' in rcards:
                    low_pick.append('3C')
                    high_pick.append('3C')
                else:
                    low_pick.append(rcards[0])
                    high_pick.append(rcards[-1] if r == key_rank else rcards[0])
            low_sorted = sorted(low_pick, key=card_value)
            if classify_hand(low_sorted)[0] == "straight":
                straights.append(low_sorted)
            high_sorted = sorted(high_pick, key=card_value)
            if high_sorted != low_sorted and classify_hand(high_sorted)[0] == "straight":
                straights.append(high_sorted)

    straights.sort(key=lambda c: classify_hand(c)[1])
    straight_flushes.sort(key=lambda c: classify_hand(c)[1])

    # 4. 葫蘆 (3+2)：三條配最小可用對子 (優先配純對子，避免拆另一組三條/鐵支)
    full_houses: list[list[str]] = []
    pair_source_ranks = sorted(
        [r for r in ordered_ranks if len(by_rank[r]) >= 2],
        key=lambda r: (0 if len(by_rank[r]) == 2 else 1, RANK_MAP[r])
    )
    for r in ordered_ranks:
        if len(by_rank[r]) >= 3:
            trip = by_rank[r][:3]
            if must_include_3c and r == '3' and '3C' in by_rank[r]:
                trip = ['3C'] + [c for c in by_rank[r] if c != '3C'][:2]
            for pr in pair_source_ranks:
                if pr == r:
                    continue
                wing = by_rank[pr][:2]
                if must_include_3c and pr == '3' and '3C' in by_rank[pr]:
                    wing = ['3C'] + [c for c in by_rank[pr] if c != '3C'][:1]
                fh = sorted(trip + wing, key=card_value)
                full_houses.append(fh)
                break  # 每個三條配最省的一組對子即可（若需含 3C 也再檢查 3 對）
            if must_include_3c and '3' in by_rank and len(by_rank['3']) >= 2 and r != '3':
                wing_3c = ['3C'] + [c for c in by_rank['3'] if c != '3C'][:1]
                fh_3c = sorted(trip + wing_3c, key=card_value)
                if fh_3c not in full_houses:
                    full_houses.append(fh_3c)
    full_houses.sort(key=lambda c: classify_hand(c)[1])

    # 5. 鐵支 (4+1)：四張配最小單張雜牌
    quads: list[list[str]] = []
    kicker_order = sorted(
        sorted_hand,
        key=lambda c: (0 if c == '3C' and must_include_3c else 1, len(by_rank[_parse_card(c)[0]]), card_value(c))
    )
    for r in ordered_ranks:
        if len(by_rank[r]) == 4:
            quad = by_rank[r][:]
            for kc in kicker_order:
                if _parse_card(kc)[0] != r:
                    quads.append(sorted(quad + [kc], key=card_value))
                    break

    if not table_cards:
        # 自由出牌時：都放入候選清單（5 張組、對子、單張）
        candidates.extend(straights)
        candidates.extend(full_houses)
        candidates.extend(pairs)
        candidates.extend(singles)
        candidates.extend(quads)
        candidates.extend(straight_flushes)
    else:
        t_len = len(table_cards)
        if t_len == 1:
            candidates.extend(singles)
            candidates.extend(quads)
            candidates.extend(straight_flushes)
        elif t_len == 2:
            candidates.extend(pairs)
            candidates.extend(quads)
            candidates.extend(straight_flushes)
        elif t_len == 5:
            candidates.extend(straights)
            candidates.extend(full_houses)
            candidates.extend(quads)
            candidates.extend(straight_flushes)

    # 過濾合法性、首手 ♣3 規則與壓牌條件，並去除重複
    seen = set()
    valid: list[list[str]] = []
    for play in candidates:
        if must_include_3c and "3C" not in play:
            continue
        if table_cards and not can_beat(play, table_cards):
            continue
        sig = tuple(sorted(play, key=card_value))
        if sig not in seen:
            seen.add(sig)
            valid.append(list(sig))

    return valid


def _is_exciting_play(cards: list[str], hand_type: str) -> bool:
    """判斷是否為高潮大招（炸彈、一條龍、同花順、老二、或五張牌型）"""
    if hand_type in ("four_of_a_kind", "straight_flush", "dragon"):
        return True
    if any(_parse_card(c)[0] == '2' for c in cards):
        return True
    return False


def _pick_hero_quote(avatar_id: str, event_kind: str) -> str:
    hero = HERO_ROSTER.get(avatar_id) or HERO_ROSTER["superman"]
    pool = hero["quotes"].get(event_kind) or hero["quotes"]["play_normal"]
    return random.choice(pool)


# ==========================================
# 2. 房間與對戰管理器 (BigTwoRoomManager)
# ==========================================

class BigTwoRoomManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.rooms: dict[str, dict] = {}

    def _prune_stale_rooms(self):
        """清理超過 6 小時未活動的閒置房間，避免記憶體堆積"""
        now = time.time()
        stale_ids = [
            rid for rid, r in self.rooms.items()
            if now - r.get("updated_at", now) > 21600
        ]
        for rid in stale_ids:
            self.rooms.pop(rid, None)

    def _normalize_avatar(self, avatar: str | None) -> str:
        if avatar and avatar in HERO_ROSTER:
            return avatar
        return "superman"

    def _pick_ai_heroes(self, existing_avatars: list[str], count: int) -> list[dict]:
        available = [h for hid, h in HERO_ROSTER.items() if hid not in existing_avatars]
        random.shuffle(available)
        picked = []
        all_heroes = list(HERO_ROSTER.values())
        for i in range(count):
            hero = available[i] if i < len(available) else random.choice(all_heroes)
            picked.append(hero)
        return picked

    def create_single_game(self, nickname: str = "玩家", avatar: str = "superman") -> dict:
        with self.lock:
            self._prune_stale_rooms()
            room_id = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=4))
            while room_id in self.rooms:
                room_id = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=4))
            player_id = str(uuid.uuid4())
            hero_id = self._normalize_avatar(avatar)
            nickname = (nickname or "玩家").strip()[:16] or "玩家"

            ai_heroes = self._pick_ai_heroes([hero_id], 3)
            players = [
                {
                    "id": player_id,
                    "nickname": nickname,
                    "avatar": hero_id,
                    "hero_title": HERO_ROSTER[hero_id]["title"],
                    "is_ai": False,
                    "hand_count": 13,
                    "score": 0,
                    "wins": 0,
                    "last_action": None,
                }
            ]
            for h in ai_heroes:
                players.append({
                    "id": f"ai_{uuid.uuid4().hex[:6]}",
                    "nickname": h["name"],
                    "avatar": h["id"],
                    "hero_title": h["title"],
                    "is_ai": True,
                    "hand_count": 13,
                    "score": 0,
                    "wins": 0,
                    "last_action": None,
                })

            room = {
                "room_id": room_id,
                "status": "waiting",
                "host_id": player_id,
                "round_number": 0,
                "players": players,
                "hands": {p["id"]: [] for p in players},
                "current_turn_index": 0,
                "table_cards": [],
                "table_hand_type": "",
                "table_hand_label": "",
                "table_player_id": None,
                "pass_streak": 0,
                "winner": None,
                "winner_id": None,
                "round_summary": None,
                "action_seq": 0,
                "action_history": [],
                "log": [f"🎬 {nickname} 召集了英雄牌局 {room_id}！"],
                "updated_at": time.time(),
            }
            self.rooms[room_id] = room
            self._start_game_internal(room_id)
            return {"room_id": room_id, "player_id": player_id, "status": room["status"]}

    def join_or_create_room(self, room_id: str, nickname: str, avatar: str = "superman") -> dict:
        with self.lock:
            self._prune_stale_rooms()
            room_id = (room_id or "").upper().strip()
            player_id = str(uuid.uuid4())
            hero_id = self._normalize_avatar(avatar)
            nickname = (nickname or "玩家").strip()[:16] or "玩家"

            if not room_id:
                room_id = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=4))
                while room_id in self.rooms:
                    room_id = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=4))

            if room_id not in self.rooms:
                players = [{
                    "id": player_id,
                    "nickname": nickname,
                    "avatar": hero_id,
                    "hero_title": HERO_ROSTER[hero_id]["title"],
                    "is_ai": False,
                    "hand_count": 13,
                    "score": 0,
                    "wins": 0,
                    "last_action": None,
                }]
                room = {
                    "room_id": room_id,
                    "status": "waiting",
                    "host_id": player_id,
                    "round_number": 0,
                    "players": players,
                    "hands": {player_id: []},
                    "current_turn_index": 0,
                    "table_cards": [],
                    "table_hand_type": "",
                    "table_hand_label": "",
                    "table_player_id": None,
                    "pass_streak": 0,
                    "winner": None,
                    "winner_id": None,
                    "round_summary": None,
                    "action_seq": 0,
                    "action_history": [],
                    "log": [f"🎬 {nickname} ({HERO_ROSTER[hero_id]['name']}) 建立了房間 {room_id}"],
                    "updated_at": time.time(),
                }
                self.rooms[room_id] = room
            else:
                room = self.rooms[room_id]
                if room["status"] != "waiting":
                    raise ValueError("遊戲已經開始，無法中途加入（請等待下一局或開新房）")
                if len(room["players"]) >= 4:
                    raise ValueError("房間已滿 (最多 4 位英雄)")

                room["players"].append({
                    "id": player_id,
                    "nickname": nickname,
                    "avatar": hero_id,
                    "hero_title": HERO_ROSTER[hero_id]["title"],
                    "is_ai": False,
                    "hand_count": 13,
                    "score": 0,
                    "wins": 0,
                    "last_action": None,
                })
                room["hands"][player_id] = []
                room["log"].append(f"⚡ {nickname} ({HERO_ROSTER[hero_id]['name']}) 加入了房間！")
                room["updated_at"] = time.time()

            return {"room_id": room_id, "player_id": player_id}

    def start_room_game(self, room_id: str, player_id: str) -> dict:
        with self.lock:
            room = self._get_room(room_id)
            if room["host_id"] != player_id:
                raise ValueError("只有房主可以開始遊戲")
            if room["status"] != "waiting":
                raise ValueError("遊戲已經開始或結束")

            self._start_game_internal(room_id)
            return self._get_state_dict(room, player_id)

    def restart_room_game(self, room_id: str, player_id: str) -> dict:
        """同房間再來一局（保留英雄陣容與累計戰績分數）"""
        with self.lock:
            room = self._get_room(room_id)
            if not any(p["id"] == player_id for p in room["players"]):
                raise ValueError("您不在此房間內")
            if room["status"] != "finished":
                raise ValueError("目前牌局尚未結束")

            self._start_game_internal(room_id)
            return self._get_state_dict(room, player_id)

    def _record_action(self, room: dict, event: dict):
        room["action_seq"] += 1
        event["seq"] = room["action_seq"]
        room["action_history"].append(event)
        if len(room["action_history"]) > 40:
            room["action_history"] = room["action_history"][-40:]

    def _start_game_internal(self, room_id: str):
        room = self.rooms[room_id]
        used_avatars = [p.get("avatar", "superman") for p in room["players"]]
        missing = 4 - len(room["players"])
        if missing > 0:
            ai_heroes = self._pick_ai_heroes(used_avatars, missing)
            for h in ai_heroes:
                ai_id = f"ai_{uuid.uuid4().hex[:6]}"
                room["players"].append({
                    "id": ai_id,
                    "nickname": h["name"],
                    "avatar": h["id"],
                    "hero_title": h["title"],
                    "is_ai": True,
                    "hand_count": 13,
                    "score": 0,
                    "wins": 0,
                    "last_action": None,
                })
                room["hands"][ai_id] = []

        suits = ['C', 'D', 'H', 'S']
        ranks = ['3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A', '2']
        deck = [r + s for r in ranks for s in suits]
        random.shuffle(deck)

        for i, p in enumerate(room["players"]):
            p_hand = sorted(deck[i * 13:(i + 1) * 13], key=card_value)
            room["hands"][p["id"]] = p_hand
            p["hand_count"] = len(p_hand)
            p["last_action"] = None

        start_idx = 0
        for i, p in enumerate(room["players"]):
            if "3C" in room["hands"][p["id"]]:
                start_idx = i
                break

        room["round_number"] = room.get("round_number", 0) + 1
        room["current_turn_index"] = start_idx
        room["status"] = "playing"
        room["table_cards"] = []
        room["table_hand_type"] = ""
        room["table_hand_label"] = ""
        room["table_player_id"] = None
        room["pass_streak"] = 0
        room["winner"] = None
        room["winner_id"] = None
        room["round_summary"] = None
        room["updated_at"] = time.time()

        starter = room["players"][start_idx]
        room["log"].append(
            f"🃏 第 {room['round_number']} 局開戰！由持有梅花 3 (♣3) 的【{starter['nickname']}】率先出牌！"
        )
        self._record_action(room, {
            "type": "round_start",
            "round_number": room["round_number"],
            "player_id": starter["id"],
            "nickname": starter["nickname"],
            "avatar": starter.get("avatar", "superman"),
        })

        self._process_ai_turns(room)

    def _apply_play(self, room: dict, player: dict, cards: list[str], p_type: str):
        pid = player["id"]
        hand = room["hands"][pid]
        sorted_play = sorted([c.strip().upper() for c in cards], key=card_value)
        for c in sorted_play:
            hand.remove(c)
        player["hand_count"] = len(hand)

        # 清空場上先前的 Pass 標記，突顯最新出牌者
        for p in room["players"]:
            if p["last_action"] == "pass":
                p["last_action"] = None
        player["last_action"] = "play"

        hand_label = HAND_TYPE_LABELS.get(p_type, p_type)
        is_big = _is_exciting_play(sorted_play, p_type)
        avatar_id = player.get("avatar", "superman")

        if len(hand) == 0:
            quote = _pick_hero_quote(avatar_id, "win")
        elif is_big:
            quote = _pick_hero_quote(avatar_id, "play_big")
        elif len(sorted_play) >= 5:
            quote = _pick_hero_quote(avatar_id, "play_combo")
        elif len(hand) <= 2:
            quote = _pick_hero_quote(avatar_id, "alert")
        else:
            quote = _pick_hero_quote(avatar_id, "play_normal")

        room["table_cards"] = sorted_play
        room["table_hand_type"] = p_type
        room["table_hand_label"] = hand_label
        room["table_player_id"] = pid
        room["pass_streak"] = 0
        room["updated_at"] = time.time()

        alert_tag = f" 🚨(剩 {len(hand)} 張拉警報!)" if 0 < len(hand) <= 2 else ""
        room["log"].append(
            f"🔥 {player['nickname']} 打出【{hand_label}】{', '.join(sorted_play)}{alert_tag}"
        )

        self._record_action(room, {
            "type": "play",
            "player_id": pid,
            "nickname": player["nickname"],
            "avatar": avatar_id,
            "cards": sorted_play,
            "hand_type": p_type,
            "hand_label": hand_label,
            "is_big": is_big,
            "has_spade_two": ("2S" in sorted_play),
            "quote": quote,
            "remaining": len(hand),
        })

        if len(hand) == 0:
            self._finish_round(room, player)
            return True
        return False

    def _finish_round(self, room: dict, winner: dict):
        room["status"] = "finished"
        room["winner"] = winner["nickname"]
        room["winner_id"] = winner["id"]
        winner["wins"] = winner.get("wins", 0) + 1

        details = []
        total_gain = 0
        for p in room["players"]:
            rem_cards = room["hands"].get(p["id"], [])
            rem_count = len(rem_cards)
            if p["id"] == winner["id"]:
                details.append({
                    "player_id": p["id"],
                    "nickname": p["nickname"],
                    "avatar": p.get("avatar", "superman"),
                    "is_winner": True,
                    "remaining_count": 0,
                    "remaining_cards": [],
                    "multiplier": 1,
                    "reasons": ["🏆 本局大贏家"],
                    "delta": 0,  # 稍後填入總贏分
                })
                continue

            mult = 1
            reasons = []
            if rem_count == 13:
                mult *= 4
                reasons.append("全關 13 張 (×4)")
            elif rem_count >= 10:
                mult *= 3
                reasons.append(f"剩 {rem_count} 張 (×3)")
            elif rem_count >= 8:
                mult *= 2
                reasons.append(f"剩 {rem_count} 張 (×2)")

            twos_held = [c for c in rem_cards if _parse_card(c)[0] == '2']
            for tc in twos_held:
                mult *= 2
                reasons.append("黑桃老二悶死 (×2)" if tc == "2S" else f"老二 {tc} 未出 (×2)")

            penalty = rem_count * mult
            p["score"] = p.get("score", 0) - penalty
            total_gain += penalty
            details.append({
                "player_id": p["id"],
                "nickname": p["nickname"],
                "avatar": p.get("avatar", "superman"),
                "is_winner": False,
                "remaining_count": rem_count,
                "remaining_cards": rem_cards,
                "multiplier": mult,
                "reasons": reasons or ["一般結算 (×1)"],
                "delta": -penalty,
            })

        winner["score"] = winner.get("score", 0) + total_gain
        for d in details:
            if d["is_winner"]:
                d["delta"] = total_gain
            p_obj = next((x for x in room["players"] if x["id"] == d["player_id"]), None)
            d["total_score"] = p_obj["score"] if p_obj else 0

        room["round_summary"] = {
            "round_number": room["round_number"],
            "winner_id": winner["id"],
            "winner_nickname": winner["nickname"],
            "winner_avatar": winner.get("avatar", "superman"),
            "total_gain": total_gain,
            "details": details,
        }
        room["log"].append(
            f"🎉 第 {room['round_number']} 局結束！【{winner['nickname']}】大獲全勝 (+{total_gain} 分)！"
        )
        self._record_action(room, {
            "type": "win",
            "player_id": winner["id"],
            "nickname": winner["nickname"],
            "avatar": winner.get("avatar", "superman"),
            "total_gain": total_gain,
            "quote": _pick_hero_quote(winner.get("avatar", "superman"), "win"),
        })

    def _apply_pass(self, room: dict, player: dict):
        room["pass_streak"] += 1
        player["last_action"] = "pass"
        avatar_id = player.get("avatar", "superman")
        quote = _pick_hero_quote(avatar_id, "pass")
        room["updated_at"] = time.time()

        room["log"].append(f"💨 {player['nickname']} 選擇過牌 (Pass)")
        self._record_action(room, {
            "type": "pass",
            "player_id": player["id"],
            "nickname": player["nickname"],
            "avatar": avatar_id,
            "quote": quote,
            "remaining": player["hand_count"],
        })

        active_players_count = len(room["players"])
        if room["pass_streak"] >= active_players_count - 1:
            # 關鍵修正：三家過牌後，必須將回合精準交還給桌面牌控制者 (上一手贏家)！
            controller_id = room["table_player_id"]
            winner_idx = None
            for idx, p in enumerate(room["players"]):
                if p["id"] == controller_id:
                    winner_idx = idx
                    break
            if winner_idx is not None:
                room["current_turn_index"] = winner_idx
            else:
                self._next_turn(room)

            controller_player = room["players"][room["current_turn_index"]]
            room["table_cards"] = []
            room["table_hand_type"] = ""
            room["table_hand_label"] = ""
            room["table_player_id"] = None
            room["pass_streak"] = 0
            for p in room["players"]:
                p["last_action"] = None

            room["log"].append(f"✨ 三家過牌！桌面清空，由【{controller_player['nickname']}】重新掌握自由出牌權！")
            self._record_action(room, {
                "type": "clear",
                "player_id": controller_player["id"],
                "nickname": controller_player["nickname"],
                "avatar": controller_player.get("avatar", "superman"),
            })
        else:
            self._next_turn(room)

    def play_cards(self, room_id: str, player_id: str, cards: list[str]) -> dict:
        with self.lock:
            room = self._get_room(room_id)
            if room["status"] != "playing":
                raise ValueError("遊戲未進行中")

            current_player = room["players"][room["current_turn_index"]]
            if current_player["id"] != player_id:
                raise ValueError("還沒輪到您的回合")

            if not cards or not isinstance(cards, list):
                raise ValueError("必須選擇要出的牌")

            norm_cards = []
            for raw in cards:
                r, s = _parse_card(raw)
                if not r or not s:
                    raise ValueError(f"無效的牌面格式: {raw}")
                norm_cards.append(f"{r}{s}")

            if len(set(norm_cards)) != len(norm_cards):
                raise ValueError("不可重複選取同一張牌")

            player_hand = room["hands"][player_id]
            for c in norm_cards:
                if c not in player_hand:
                    raise ValueError(f"您手牌中沒有這張牌: {c}")

            is_first_turn = (
                room["table_player_id"] is None
                and all(len(h) == 13 for h in room["hands"].values())
            )
            if is_first_turn and "3C" not in norm_cards:
                raise ValueError("開局第一手牌必須包含梅花 3 (♣3)")

            p_type, _ = classify_hand(norm_cards)
            if not p_type:
                if len(norm_cards) == 3:
                    raise ValueError("台灣大老二不可單獨出三條，請多配一對湊成 5 張「葫蘆」！")
                if len(norm_cards) == 4:
                    raise ValueError("鐵支需搭配 1 張雜牌湊滿 5 張才能出牌喔！")
                raise ValueError("不合法的牌型（支援：單張、對子、順子、葫蘆、鐵支、同花順）")

            if room["table_cards"] and room["table_player_id"] != player_id:
                if not can_beat(norm_cards, room["table_cards"]):
                    raise ValueError("牌型不符或點數/花色無法壓過桌面上的牌")

            finished = self._apply_play(room, current_player, norm_cards, p_type)
            if finished:
                return self._get_state_dict(room, player_id)

            self._next_turn(room)
            self._process_ai_turns(room)
            return self._get_state_dict(room, player_id)

    def pass_turn(self, room_id: str, player_id: str) -> dict:
        with self.lock:
            room = self._get_room(room_id)
            if room["status"] != "playing":
                raise ValueError("遊戲未進行中")

            current_player = room["players"][room["current_turn_index"]]
            if current_player["id"] != player_id:
                raise ValueError("還沒輪到您的回合")

            if not room["table_cards"] or room["table_player_id"] == player_id:
                raise ValueError("您擁有自由出牌權，請任選合法牌型出牌（不可過牌）")

            self._apply_pass(room, current_player)
            self._process_ai_turns(room)
            return self._get_state_dict(room, player_id)

    def send_taunt(self, room_id: str, player_id: str, taunt_id: str = "bring_it") -> dict:
        with self.lock:
            room = self._get_room(room_id)
            sender = next((p for p in room["players"] if p["id"] == player_id), None)
            if not sender:
                raise ValueError("您不在此房間內")

            text = TAUNT_PRESETS.get(taunt_id) or TAUNT_PRESETS["bring_it"]
            room["updated_at"] = time.time()
            room["log"].append(f"💬 {sender['nickname']} 嗆聲：{text}")
            self._record_action(room, {
                "type": "taunt",
                "player_id": sender["id"],
                "nickname": sender["nickname"],
                "avatar": sender.get("avatar", "superman"),
                "quote": text,
            })
            return self._get_state_dict(room, player_id)

    def get_hint(self, room_id: str, player_id: str, cycle_index: int = 0) -> dict:
        with self.lock:
            room = self._get_room(room_id)
            my_hand = room["hands"].get(player_id, [])
            is_first_turn = (
                room["table_player_id"] is None
                and all(len(h) == 13 for h in room["hands"].values())
            )
            effective_table = (
                None if (not room["table_cards"] or room["table_player_id"] == player_id)
                else room["table_cards"]
            )
            plays = find_valid_plays(my_hand, effective_table, must_include_3c=is_first_turn)
            if not plays:
                return {"plays_count": 0, "recommended": [], "hand_type": "", "hand_label": "無牌可壓（建議過牌）"}
            chosen = plays[cycle_index % len(plays)]
            htype, _ = classify_hand(chosen)
            return {
                "plays_count": len(plays),
                "recommended": chosen,
                "hand_type": htype,
                "hand_label": HAND_TYPE_LABELS.get(htype, htype),
            }

    def get_room_state(self, room_id: str, player_id: str) -> dict:
        with self.lock:
            room = self._get_room(room_id)
            return self._get_state_dict(room, player_id)

    def _get_room(self, room_id: str) -> dict:
        room_id = (room_id or "").upper().strip()
        if room_id not in self.rooms:
            raise ValueError(f"找不到房間: {room_id}")
        return self.rooms[room_id]

    def _next_turn(self, room: dict):
        room["current_turn_index"] = (room["current_turn_index"] + 1) % len(room["players"])

    def _choose_ai_play(self, room: dict, ai_player: dict) -> list[str] | None:
        """智慧型 AI 決策：支援五張牌型領出/壓制、拆牌保護、拉警報封鎖與關鍵炸彈"""
        ai_id = ai_player["id"]
        ai_hand = room["hands"][ai_id]
        if not ai_hand:
            return None

        table_cards = room["table_cards"]
        table_pid = room["table_player_id"]
        is_free_lead = (not table_cards or table_pid == ai_id)
        is_first_turn = (
            table_pid is None
            and all(len(h) == 13 for h in room["hands"].values())
        )

        effective_table = None if is_free_lead else table_cards
        valid_plays = find_valid_plays(ai_hand, effective_table, must_include_3c=is_first_turn)
        if not valid_plays:
            return None

        # 統計各點數張數，用來避免無謂拆散對子或三條
        rank_freq: dict[str, int] = {}
        for c in ai_hand:
            r = _parse_card(c)[0]
            rank_freq[r] = rank_freq.get(r, 0) + 1

        next_idx = (room["current_turn_index"] + 1) % len(room["players"])
        next_player = room["players"][next_idx]
        min_opp_cards = min(
            p["hand_count"] for p in room["players"] if p["id"] != ai_id
        )

        # 若有一條龍直接帥氣完勝！
        for vp in valid_plays:
            if len(vp) == 13:
                return vp

        # 情境 A：AI 擁有自由出牌權
        if is_free_lead:
            five_card_plays = [
                p for p in valid_plays
                if len(p) == 5 and classify_hand(p)[0] in ("straight", "full_house")
            ]
            pair_plays = [p for p in valid_plays if len(p) == 2]
            single_plays = [p for p in valid_plays if len(p) == 1]

            if is_first_turn:
                # 首手含 ♣3：若有五張牌型或對子能順便帶走 ♣3，優先打組合牌！
                if five_card_plays:
                    return five_card_plays[0]
                if pair_plays:
                    return pair_plays[0]
                return single_plays[0] if single_plays else valid_plays[0]

            # 若只剩最後一手就能直接脫手獲勝，立刻打出！
            for vp in valid_plays:
                if len(vp) == len(ai_hand):
                    return vp

            # 下家只剩 1 張牌拉警報：避免餵小單張！優先出五張、對子，或出最大單張封門！
            if next_player["hand_count"] == 1:
                if five_card_plays:
                    return five_card_plays[0]
                if pair_plays:
                    return pair_plays[0]
                if single_plays:
                    return single_plays[-1]

            # 平常自由領出：優先消化不含老二 (2) 的五張組合 -> 不含老二的小對子 -> 純單張
            non_two_fives = [p for p in five_card_plays if all(_parse_card(c)[0] != '2' for c in p)]
            if non_two_fives:
                return non_two_fives[0]

            non_two_pairs = [
                p for p in pair_plays
                if _parse_card(p[0])[0] != '2' and rank_freq.get(_parse_card(p[0])[0], 0) == 2
            ]
            if non_two_pairs and (len(ai_hand) <= 10 or random.random() < 0.72):
                return non_two_pairs[0]

            pure_singles = [
                p for p in single_plays
                if rank_freq.get(_parse_card(p[0])[0], 0) == 1 and _parse_card(p[0])[0] != '2'
            ]
            if pure_singles:
                return pure_singles[0]

            if five_card_plays:
                return five_card_plays[0]
            if pair_plays and _parse_card(pair_plays[0][0])[0] != '2':
                return pair_plays[0]
            return single_plays[0] if single_plays else valid_plays[0]

        # 情境 B：跟牌壓制桌面
        t_len = len(table_cards)
        normal_matches = [p for p in valid_plays if len(p) == t_len and classify_hand(p)[0] not in ("four_of_a_kind", "straight_flush")]
        bomb_matches = [p for p in valid_plays if classify_hand(p)[0] in ("four_of_a_kind", "straight_flush")]

        # 若能一手直接出完獲勝，毫不猶豫出牌！
        for vp in valid_plays:
            if len(vp) == len(ai_hand):
                return vp

        if normal_matches:
            # 對手剩 <= 2 張拉警報時，若出單張則用較大牌頂住下家
            if min_opp_cards <= 2 and next_player["hand_count"] <= 2 and t_len == 1:
                return normal_matches[-1]

            # 單張跟牌時，優先挑不拆對子/三條/鐵支的牌
            if t_len == 1:
                unsplit = [
                    p for p in normal_matches
                    if rank_freq.get(_parse_card(p[0])[0], 0) == 1
                ]
                candidates_pool = unsplit if unsplit else normal_matches
            elif t_len == 2:
                unsplit = [
                    p for p in normal_matches
                    if rank_freq.get(_parse_card(p[0])[0], 0) == 2
                ]
                candidates_pool = unsplit if unsplit else normal_matches
            else:
                candidates_pool = normal_matches

            chosen = candidates_pool[0]
            # 若手牌還很多 (>= 9 張) 且沒有人拉警報，盡量不要太早浪費老二對子或黑桃 2
            uses_two = any(_parse_card(c)[0] == '2' for c in chosen)
            if uses_two and len(ai_hand) >= 9 and min_opp_cards >= 5:
                if t_len >= 2 or "2S" in chosen:
                    if random.random() < 0.55:
                        return None
            return chosen

        # 無一般牌可壓，考慮是否動用鐵支 / 同花順炸彈！
        if bomb_matches:
            table_has_high = any(_parse_card(c)[0] in ('A', '2') for c in table_cards)
            if min_opp_cards <= 4 or len(ai_hand) <= 7 or table_has_high:
                return bomb_matches[0]

        return None

    def _process_ai_turns(self, room: dict):
        safety_steps = 0
        while room["status"] == "playing" and safety_steps < 60:
            safety_steps += 1
            current_player = room["players"][room["current_turn_index"]]
            if not current_player["is_ai"]:
                break

            chosen_play = self._choose_ai_play(room, current_player)
            if chosen_play:
                p_type, _ = classify_hand(chosen_play)
                finished = self._apply_play(room, current_player, chosen_play, p_type)
                if finished:
                    break
                self._next_turn(room)
            else:
                self._apply_pass(room, current_player)

    def _get_state_dict(self, room: dict, player_id: str) -> dict:
        my_hand = room["hands"].get(player_id, [])
        is_my_turn = False
        if room["status"] == "playing" and room["players"]:
            curr = room["players"][room["current_turn_index"]]
            is_my_turn = (curr["id"] == player_id)

        is_free_lead = (
            not room["table_cards"] or room["table_player_id"] == player_id
        )
        is_first_turn = (
            room["table_player_id"] is None
            and all(len(h) == 13 for h in room["hands"].values())
        )

        public_players = []
        for idx, p in enumerate(room["players"]):
            public_players.append({
                "id": p["id"],
                "seat_index": idx,
                "nickname": p["nickname"],
                "avatar": p.get("avatar", "superman"),
                "hero_title": p.get("hero_title", HERO_ROSTER.get(p.get("avatar", "superman"), HERO_ROSTER["superman"])["title"]),
                "is_ai": p["is_ai"],
                "hand_count": p["hand_count"],
                "score": p.get("score", 0),
                "wins": p.get("wins", 0),
                "last_action": p.get("last_action"),
                "is_me": (p["id"] == player_id),
                "is_current": (
                    room["status"] == "playing"
                    and room["players"][room["current_turn_index"]]["id"] == p["id"]
                ),
            })

        return {
            "room_id": room["room_id"],
            "status": room["status"],
            "round_number": room.get("round_number", 1),
            "host_id": room["host_id"],
            "is_host": (room["host_id"] == player_id),
            "players": public_players,
            "my_hand": my_hand,
            "current_turn_index": room["current_turn_index"],
            "is_my_turn": is_my_turn,
            "is_free_lead": is_free_lead,
            "is_first_turn": is_first_turn,
            "can_pass": (is_my_turn and not is_free_lead),
            "table_cards": room["table_cards"],
            "table_hand_type": room.get("table_hand_type", ""),
            "table_hand_label": room.get("table_hand_label", ""),
            "table_player_id": room["table_player_id"],
            "pass_streak": room["pass_streak"],
            "winner": room["winner"],
            "winner_id": room.get("winner_id"),
            "round_summary": room.get("round_summary"),
            "action_seq": room.get("action_seq", 0),
            "recent_actions": room.get("action_history", [])[-20:],
            "log": room["log"][-20:],
        }


# 全域 Manager 實例
global_manager = BigTwoRoomManager()


# ==========================================
# 3. 模組層級便利介面 (相容規格與測試用)
# ==========================================

def create_single_player_game(nickname: str = "玩家", avatar: str = "superman") -> dict:
    return global_manager.create_single_game(nickname, avatar)


def join_or_create_room(room_id: str, nickname: str, avatar: str = "superman") -> dict:
    return global_manager.join_or_create_room(room_id, nickname, avatar)


def start_room_game(room_id: str, player_id: str) -> dict:
    return global_manager.start_room_game(room_id, player_id)


def restart_room_game(room_id: str, player_id: str) -> dict:
    return global_manager.restart_room_game(room_id, player_id)


def play_cards(room_id: str, player_id: str, cards: list[str]) -> dict:
    return global_manager.play_cards(room_id, player_id, cards)


def pass_turn(room_id: str, player_id: str) -> dict:
    return global_manager.pass_turn(room_id, player_id)


def send_taunt(room_id: str, player_id: str, taunt_id: str = "bring_it") -> dict:
    return global_manager.send_taunt(room_id, player_id, taunt_id)


def get_hint(room_id: str, player_id: str, cycle_index: int = 0) -> dict:
    return global_manager.get_hint(room_id, player_id, cycle_index)


def get_room_state(room_id: str, player_id: str) -> dict:
    return global_manager.get_room_state(room_id, player_id)


# ==========================================
# 4. 超級英雄爆笑視覺前端與飛牌動畫介面
# ==========================================

EMBEDDED_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <link rel="icon" type="image/webp" href="/assets/icons/superman.webp">
    <title>台灣大老二：超級英雄爆笑對決 (Superhero Big Two)</title>
    <style>
        :root {
            --gold: #fbbf24;
            --gold-bright: #fde047;
            --felt-light: #156534;
            --felt-dark: #062814;
            --panel-bg: rgba(10, 20, 32, 0.84);
            --card-w: 66px;
            --card-h: 98px;
        }
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: "Microsoft JhengHei", "PingFang TC", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
        body {
            background: radial-gradient(circle at 50% 20%, #172554 0%, #090d1a 70%, #040711 100%);
            color: #f8fafc;
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 12px 14px 24px;
            overflow-x: hidden;
        }
        /* 漫畫網點背景紋理 */
        body::before {
            content: "";
            position: fixed;
            inset: 0;
            background-image: radial-gradient(rgba(255,255,255,0.05) 1px, transparent 1px);
            background-size: 18px 18px;
            pointer-events: none;
            z-index: 0;
        }

        .top-header {
            width: 100%;
            max-width: 1120px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
            z-index: 2;
            gap: 10px;
            flex-wrap: wrap;
        }
        .brand-title {
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .brand-badge {
            background: linear-gradient(135deg, #ef4444, #f59e0b);
            color: #fff;
            font-weight: 900;
            font-size: 0.78rem;
            padding: 4px 10px;
            border-radius: 999px;
            border: 2px solid #fde047;
            box-shadow: 0 2px 8px rgba(239,68,68,0.5);
            transform: rotate(-3deg);
        }
        h1 {
            font-size: 1.45rem;
            font-weight: 900;
            letter-spacing: 1px;
            background: linear-gradient(to right, #fde047, #fb923c, #fde047);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            filter: drop-shadow(0 2px 4px rgba(0,0,0,0.7));
        }

        .container { width: 100%; max-width: 1120px; z-index: 2; display: flex; flex-direction: column; gap: 12px; }

        /* 大廳選角面板 */
        .lobby-panel {
            background: var(--panel-bg);
            border: 2px solid rgba(251, 191, 36, 0.45);
            border-radius: 18px;
            padding: 24px;
            box-shadow: 0 18px 40px rgba(0,0,0,0.6);
            backdrop-filter: blur(10px);
        }
        .lobby-subtitle {
            color: #cbd5e1;
            font-size: 0.95rem;
            margin-bottom: 16px;
        }
        .hero-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(122px, 1fr));
            gap: 10px;
            margin-bottom: 20px;
        }
        .hero-pick-card {
            background: rgba(30, 41, 59, 0.75);
            border: 2px solid rgba(255,255,255,0.14);
            border-radius: 14px;
            padding: 10px 8px;
            text-align: center;
            cursor: pointer;
            transition: transform 0.18s, border-color 0.18s, box-shadow 0.18s, background 0.18s;
            user-select: none;
        }
        .hero-pick-card:hover {
            transform: translateY(-4px);
            border-color: rgba(253, 224, 71, 0.65);
        }
        .hero-pick-card.active {
            background: linear-gradient(145deg, rgba(234,179,8,0.28), rgba(30,58,138,0.65));
            border-color: #fde047;
            box-shadow: 0 0 18px rgba(250, 204, 21, 0.5);
            transform: translateY(-3px) scale(1.02);
        }
        .hero-pick-avatar {
            width: 66px;
            height: 66px;
            margin: 0 auto 6px;
            border-radius: 50%;
            overflow: hidden;
            border: 2px solid rgba(255,255,255,0.4);
            background: #0f172a;
        }
        .hero-pick-name { font-weight: 800; font-size: 0.9rem; color: #f8fafc; }
        .hero-pick-title { font-size: 0.73rem; color: #fbbf24; margin-top: 2px; }

        .lobby-form {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            align-items: center;
            justify-content: center;
            padding-top: 10px;
            border-top: 1px solid rgba(255,255,255,0.12);
        }
        input.styled-input {
            padding: 11px 14px;
            border-radius: 10px;
            border: 2px solid rgba(255,255,255,0.22);
            background: rgba(15, 23, 42, 0.9);
            color: #fff;
            font-size: 0.98rem;
            width: 195px;
            outline: none;
        }
        input.styled-input:focus { border-color: #fde047; }

        /* 按鈕樣式 */
        .btn {
            background: linear-gradient(135deg, #fde047, #f59e0b);
            color: #111827;
            border: none;
            padding: 10px 18px;
            font-weight: 900;
            font-size: 0.95rem;
            border-radius: 10px;
            cursor: pointer;
            transition: transform 0.14s, filter 0.14s, box-shadow 0.14s;
            box-shadow: 0 4px 12px rgba(245, 158, 11, 0.35);
            display: inline-flex;
            align-items: center;
            gap: 6px;
        }
        .btn:hover:not(:disabled) { transform: translateY(-2px); filter: brightness(1.08); }
        .btn:active:not(:disabled) { transform: translateY(0); }
        .btn:disabled { opacity: 0.42; cursor: not-allowed; box-shadow: none; }
        .btn-green { background: linear-gradient(135deg, #22c55e, #15803d); color: #fff; box-shadow: 0 4px 14px rgba(34,197,94,0.4); }
        .btn-danger { background: linear-gradient(135deg, #ef4444, #b91c1c); color: #fff; box-shadow: 0 4px 12px rgba(239,68,68,0.35); }
        .btn-secondary { background: rgba(51, 65, 85, 0.9); color: #e2e8f0; border: 1px solid rgba(255,255,255,0.2); box-shadow: none; }
        .btn-blue { background: linear-gradient(135deg, #38bdf8, #2563eb); color: #fff; box-shadow: 0 4px 12px rgba(37,99,235,0.35); }
        .btn-sm { padding: 6px 12px; font-size: 0.8rem; border-radius: 8px; }

        /* 遊戲主舞台與四方牌桌 */
        .game-panel {
            background: var(--panel-bg);
            border: 2px solid rgba(251, 191, 36, 0.35);
            border-radius: 18px;
            padding: 14px;
            box-shadow: 0 18px 45px rgba(0,0,0,0.65);
            backdrop-filter: blur(8px);
            display: flex;
            flex-direction: column;
        }
        .game-panel.hidden { display: none; }
        .battle-main-stage { display: block; }
        .secondary-panel {
            display: block;
            margin-top: 10px;
            background: rgba(15, 23, 42, 0.78);
            border: 1.5px solid rgba(255,255,255,0.15);
            border-radius: 16px;
            padding: 10px 12px;
        }
        .secondary-panel .taunt-bar {
            margin-top: 0;
            padding-top: 0;
            border-top: none;
        }
        .lbl-short { display: none; }
        .lbl-full { display: inline; }
        .room-topbar {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
            padding-bottom: 10px;
            margin-bottom: 10px;
            border-bottom: 1px solid rgba(255,255,255,0.12);
        }
        .room-pill {
            background: rgba(251, 191, 36, 0.15);
            border: 1px solid rgba(251, 191, 36, 0.5);
            color: #fde047;
            padding: 5px 12px;
            border-radius: 999px;
            font-weight: 800;
            font-size: 0.88rem;
        }

        /* 四家方位賭桌網格 */
        .casino-arena {
            position: relative;
            background: radial-gradient(ellipse at center, #1b7a3d 0%, #0d4a22 58%, #072812 100%);
            border: 6px solid #451a03;
            outline: 2px solid rgba(251, 191, 36, 0.5);
            border-radius: 26px;
            padding: 14px;
            min-height: 390px;
            display: grid;
            grid-template-columns: 185px 1fr 185px;
            grid-template-rows: auto 1fr auto;
            grid-template-areas:
                ". top ."
                "left center right"
                "bottom bottom bottom";
            gap: 10px;
            box-shadow: inset 0 0 50px rgba(0,0,0,0.6), 0 10px 25px rgba(0,0,0,0.5);
        }

        .seat-slot { display: flex; justify-content: center; align-items: center; position: relative; }
        .seat-top { grid-area: top; }
        .seat-left { grid-area: left; }
        .seat-right { grid-area: right; }
        .seat-bottom { grid-area: bottom; }

        /* 英雄玩家頭像席位卡 */
        .hero-seat-card {
            position: relative;
            display: flex;
            align-items: center;
            gap: 10px;
            background: rgba(15, 23, 42, 0.86);
            border: 2px solid rgba(255,255,255,0.2);
            border-radius: 16px;
            padding: 8px 12px;
            min-width: 175px;
            transition: transform 0.25s, border-color 0.25s, box-shadow 0.25s;
        }
        .hero-seat-card.current-turn {
            border-color: #fde047;
            box-shadow: 0 0 20px rgba(253, 224, 71, 0.75);
            transform: scale(1.04);
            animation: pulseTurn 1.4s infinite alternate;
        }
        @keyframes pulseTurn {
            from { box-shadow: 0 0 12px rgba(253, 224, 71, 0.55); }
            to { box-shadow: 0 0 26px rgba(253, 224, 71, 0.95); }
        }
        .hero-avatar-wrap {
            position: relative;
            width: 56px;
            height: 56px;
            border-radius: 50%;
            border: 2px solid #fde047;
            background: #0f172a;
            flex-shrink: 0;
            overflow: hidden;
        }
        .hero-seat-meta { text-align: left; line-height: 1.25; }
        .hero-seat-dir { font-size: 0.7rem; color: #94a3b8; font-weight: 700; }
        .hero-seat-name { font-size: 0.92rem; font-weight: 900; color: #fff; }
        .hero-seat-sub { font-size: 0.75rem; color: #fbbf24; }
        .hero-card-counter {
            margin-top: 4px;
            display: inline-flex;
            align-items: center;
            gap: 5px;
            background: rgba(255,255,255,0.12);
            padding: 2px 8px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 800;
        }
        .hero-card-counter.danger-siren {
            background: linear-gradient(135deg, #ef4444, #b91c1c);
            color: #fff;
            animation: sirenBlink 0.55s infinite alternate;
        }
        @keyframes sirenBlink {
            from { transform: scale(1); box-shadow: 0 0 6px #ef4444; }
            to { transform: scale(1.1); box-shadow: 0 0 16px #fde047; }
        }

        /* 漫畫對話氣泡 */
        .speech-bubble {
            position: absolute;
            bottom: calc(100% + 8px);
            left: 50%;
            transform: translateX(-50%) scale(0.85);
            background: #fff;
            color: #0f172a;
            font-weight: 900;
            font-size: 0.78rem;
            padding: 6px 11px;
            border-radius: 12px;
            border: 2px solid #0f172a;
            box-shadow: 3px 3px 0 #0f172a;
            white-space: nowrap;
            max-width: 250px;
            overflow: hidden;
            text-overflow: ellipsis;
            z-index: 30;
            opacity: 0;
            pointer-events: none;
            transition: opacity 0.2s, transform 0.2s;
        }
        .speech-bubble.visible {
            opacity: 1;
            transform: translateX(-50%) scale(1);
        }
        .speech-bubble::after {
            content: "";
            position: absolute;
            top: 100%;
            left: 50%;
            transform: translateX(-50%);
            border-width: 6px;
            border-style: solid;
            border-color: #fff transparent transparent transparent;
        }

        /* PASS 印章標籤 */
        .pass-stamp {
            position: absolute;
            top: -8px;
            right: -10px;
            background: #ef4444;
            color: #fff;
            font-weight: 900;
            font-size: 0.72rem;
            padding: 2px 8px;
            border-radius: 6px;
            border: 2px solid #fde047;
            transform: rotate(10deg);
            box-shadow: 0 2px 8px rgba(0,0,0,0.45);
            z-index: 10;
        }

        /* 中央出牌桌面舞台 */
        .desktop-stage {
            grid-area: center;
            min-height: 195px;
            background: radial-gradient(circle, rgba(255,255,255,0.07) 0%, rgba(0,0,0,0.28) 100%);
            border: 2px dashed rgba(253, 224, 71, 0.42);
            border-radius: 20px;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            padding: 14px;
            gap: 10px;
            position: relative;
        }
        .owner-banner {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: rgba(15, 23, 42, 0.88);
            border: 1.5px solid #fde047;
            padding: 5px 14px;
            border-radius: 999px;
            font-size: 0.86rem;
            font-weight: 800;
            color: #fde047;
            box-shadow: 0 4px 12px rgba(0,0,0,0.4);
        }
        .owner-mini-avatar {
            width: 26px;
            height: 26px;
            border-radius: 50%;
            overflow: hidden;
            border: 1.5px solid #fff;
            flex-shrink: 0;
        }
        .hand-type-chip {
            background: linear-gradient(135deg, #f59e0b, #dc2626);
            color: #fff;
            padding: 2px 9px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 900;
        }
        .table-cards {
            display: flex;
            gap: 8px;
            min-height: 104px;
            align-items: center;
            justify-content: center;
            flex-wrap: wrap;
        }
        .table-cards.impact-pop {
            animation: desktopSlap 0.36s cubic-bezier(0.22, 1.4, 0.36, 1);
        }
        @keyframes desktopSlap {
            0% { transform: scale(1.22); }
            60% { transform: scale(0.95); }
            100% { transform: scale(1); }
        }

        /* 精緻撲克牌樣式 */
        .card {
            width: var(--card-w);
            height: var(--card-h);
            background: linear-gradient(165deg, #ffffff 0%, #f1f5f9 100%);
            color: #0f172a;
            border-radius: 9px;
            border: 1.5px solid #cbd5e1;
            display: inline-flex;
            flex-direction: column;
            justify-content: space-between;
            padding: 5px 6px;
            font-weight: 900;
            cursor: pointer;
            user-select: none;
            box-shadow: 0 5px 12px rgba(0,0,0,0.42);
            transition: transform 0.16s cubic-bezier(0.2, 0.9, 0.3, 1.2), box-shadow 0.16s, border-color 0.16s;
            position: relative;
        }
        .card.red { color: #dc2626; }
        .card.boss-two {
            background: linear-gradient(165deg, #fef9c3 0%, #fde68a 100%);
            border: 2px solid #f59e0b;
        }
        .card-corner {
            display: flex;
            flex-direction: column;
            align-items: flex-start;
            line-height: 1;
            font-size: 0.92rem;
        }
        .card-corner.bottom {
            align-items: flex-end;
            transform: rotate(180deg);
        }
        .card-center-art {
            position: absolute;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            font-size: 1.7rem;
            line-height: 1;
            pointer-events: none;
        }
        .card-boss-tag {
            position: absolute;
            top: 3px;
            right: 4px;
            font-size: 0.62rem;
            background: #dc2626;
            color: #fde047;
            padding: 1px 4px;
            border-radius: 4px;
            font-weight: 900;
        }
        .my-hand-area .card:hover {
            transform: translateY(-10px);
            z-index: 5;
        }
        .my-hand-area .card.selected {
            transform: translateY(-20px) scale(1.05);
            border: 2.5px solid #f59e0b;
            box-shadow: 0 10px 22px rgba(250, 204, 21, 0.65);
            background: linear-gradient(165deg, #fffbeb 0%, #fef3c7 100%);
            z-index: 6;
        }

        /* 玩家底部控制與手牌區 */
        .player-dashboard {
            margin-top: 12px;
            background: rgba(15, 23, 42, 0.78);
            border: 1.5px solid rgba(255,255,255,0.15);
            border-radius: 16px;
            padding: 12px;
        }
        .assist-toolbar {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 10px;
        }
        .combo-preview-badge {
            font-size: 0.86rem;
            font-weight: 800;
            padding: 5px 12px;
            border-radius: 999px;
            background: rgba(255,255,255,0.1);
            color: #e2e8f0;
        }
        .combo-preview-badge.valid {
            background: rgba(34, 197, 94, 0.25);
            border: 1px solid #4ade80;
            color: #86efac;
        }
        .combo-preview-badge.invalid {
            background: rgba(239, 68, 68, 0.25);
            border: 1px solid #f87171;
            color: #fca5a5;
        }
        .my-hand-area {
            display: flex;
            flex-wrap: wrap;
            gap: 7px;
            min-height: 118px;
            align-items: flex-end;
            justify-content: center;
            padding: 18px 10px 8px;
            background: rgba(0, 0, 0, 0.28);
            border-radius: 12px;
        }
        .actions-bar {
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
            justify-content: center;
            align-items: center;
            margin-top: 12px;
        }
        .taunt-bar {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            justify-content: center;
            margin-top: 10px;
            padding-top: 10px;
            border-top: 1px dashed rgba(255,255,255,0.12);
        }
        .taunt-chip {
            background: rgba(30, 41, 59, 0.9);
            border: 1px solid rgba(251,191,36,0.35);
            color: #fde047;
            font-size: 0.78rem;
            font-weight: 700;
            padding: 4px 10px;
            border-radius: 999px;
            cursor: pointer;
            transition: transform 0.12s, background 0.12s;
        }
        .taunt-chip:hover {
            background: rgba(251,191,36,0.22);
            transform: scale(1.05);
        }

        .log-box {
            margin-top: 10px;
            max-height: 105px;
            overflow-y: auto;
            background: rgba(2, 6, 23, 0.75);
            border: 1px solid rgba(255,255,255,0.1);
            font-size: 0.8rem;
            padding: 8px 12px;
            border-radius: 10px;
            color: #a7f3d0;
            line-height: 1.45;
        }

        /* 飛牌動畫與漫畫爆炸特效圖層 */
        #fx-layer {
            position: fixed;
            inset: 0;
            pointer-events: none;
            z-index: 900;
            overflow: hidden;
        }
        .flying-card-group {
            position: fixed;
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 4px;
            will-change: transform, opacity;
            transition: transform 0.52s cubic-bezier(0.18, 0.89, 0.32, 1.18), opacity 0.52s ease;
            filter: drop-shadow(0 14px 20px rgba(0,0,0,0.65));
        }
        .flying-from-tag {
            background: linear-gradient(135deg, #fde047, #f97316);
            color: #0f172a;
            font-weight: 900;
            font-size: 0.78rem;
            padding: 3px 10px;
            border-radius: 999px;
            border: 2px solid #0f172a;
            white-space: nowrap;
        }
        .flying-cards-row {
            display: flex;
            gap: 5px;
        }
        .comic-burst {
            position: fixed;
            left: 50%;
            top: 44%;
            transform: translate(-50%, -50%) scale(0.2) rotate(-10deg);
            background: radial-gradient(circle, #fde047 0%, #f97316 60%, #dc2626 100%);
            color: #fff;
            font-weight: 900;
            font-size: 1.85rem;
            padding: 14px 28px;
            border-radius: 22px;
            border: 4px solid #fff;
            text-shadow: 3px 3px 0 #0f172a;
            box-shadow: 0 0 40px rgba(250, 204, 21, 0.95);
            animation: comicKapow 1.05s cubic-bezier(0.18, 1.35, 0.4, 1) forwards;
            white-space: nowrap;
        }
        @keyframes comicKapow {
            0% { transform: translate(-50%, -50%) scale(0.2) rotate(-15deg); opacity: 0; }
            28% { transform: translate(-50%, -50%) scale(1.18) rotate(4deg); opacity: 1; }
            72% { transform: translate(-50%, -50%) scale(1.02) rotate(-2deg); opacity: 1; }
            100% { transform: translate(-50%, -65%) scale(0.85) rotate(0deg); opacity: 0; }
        }
        .screen-shake {
            animation: shakeArena 0.38s ease-in-out;
        }
        @keyframes shakeArena {
            0%, 100% { transform: translateX(0); }
            20% { transform: translateX(-8px) rotate(-0.6deg); }
            45% { transform: translateX(8px) rotate(0.6deg); }
            70% { transform: translateX(-5px); }
        }

        /* 結算戰報彈窗 */
        .summary-modal-backdrop {
            position: fixed;
            inset: 0;
            background: rgba(2, 6, 23, 0.78);
            backdrop-filter: blur(5px);
            display: none;
            align-items: center;
            justify-content: center;
            z-index: 950;
            padding: 16px;
        }
        .summary-modal-backdrop.open { display: flex; }
        .summary-modal {
            background: linear-gradient(160deg, #1e293b 0%, #0f172a 100%);
            border: 3px solid #fde047;
            border-radius: 20px;
            padding: 22px;
            width: 100%;
            max-width: 540px;
            box-shadow: 0 22px 50px rgba(0,0,0,0.8);
            text-align: center;
        }
        .summary-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            background: rgba(255,255,255,0.06);
            padding: 8px 12px;
            border-radius: 12px;
            margin-bottom: 8px;
            text-align: left;
        }
        .summary-row.winner-row {
            background: linear-gradient(90deg, rgba(234,179,8,0.28), rgba(34,197,94,0.2));
            border: 1.5px solid #fde047;
        }

        .toast {
            position: fixed;
            top: 18px;
            right: 18px;
            background: #dc2626;
            color: #fff;
            font-weight: 800;
            padding: 11px 20px;
            border-radius: 10px;
            border: 2px solid #fde047;
            box-shadow: 0 8px 20px rgba(0,0,0,0.5);
            z-index: 1000;
            opacity: 0;
            transform: translateY(-10px);
            transition: opacity 0.25s, transform 0.25s;
            pointer-events: none;
        }
        .toast.show { opacity: 1; transform: translateY(0); }

        /* ==========================================
           手機精簡元件（桌機預設隱藏，完全不影響桌機版）
           ========================================== */
        .mobile-opponents-bar,
        .mobile-my-status,
        .mobile-turn-pill,
        .mobile-only-btn {
            display: none;
        }
        .mobile-speech-strip {
            display: none;
            position: absolute;
            top: 4px;
            left: 50%;
            transform: translateX(-50%) translateY(-4px);
            max-width: calc(100% - 16px);
            background: rgba(255, 255, 255, 0.96);
            color: #0f172a;
            border: 2px solid #0f172a;
            border-radius: 999px;
            padding: 2px 10px 2px 4px;
            font-size: 0.72rem;
            font-weight: 900;
            align-items: center;
            gap: 5px;
            box-shadow: 2px 2px 0 #0f172a;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            z-index: 25;
            opacity: 0;
            pointer-events: none;
            transition: opacity 0.2s, transform 0.2s;
        }
        .mobile-speech-strip.visible {
            opacity: 1;
            transform: translateX(-50%) translateY(0);
        }
        .mobile-speech-avatar {
            width: 18px;
            height: 18px;
            border-radius: 50%;
            overflow: hidden;
            border: 1px solid #0f172a;
            flex-shrink: 0;
        }
        .mobile-speech-text {
            overflow: hidden;
            text-overflow: ellipsis;
        }

        /* 對手精簡膠囊 */
        .mobile-opp-pill {
            position: relative;
            display: flex;
            align-items: center;
            gap: 6px;
            background: rgba(15, 23, 42, 0.88);
            border: 1.5px solid rgba(255, 255, 255, 0.2);
            border-radius: 10px;
            padding: 4px 6px;
            cursor: pointer;
            transition: border-color 0.2s, box-shadow 0.2s, opacity 0.2s;
            min-width: 0;
        }
        .mobile-opp-pill.current-turn {
            border-color: #fde047;
            box-shadow: 0 0 12px rgba(253, 224, 71, 0.7);
            background: rgba(30, 41, 59, 0.96);
        }
        .mobile-opp-pill.passed {
            opacity: 0.62;
        }
        .mobile-opp-pill.empty-slot {
            opacity: 0.5;
            border-style: dashed;
            justify-content: center;
            font-size: 0.7rem;
            color: #94a3b8;
        }
        .mobile-opp-avatar {
            width: 24px;
            height: 24px;
            border-radius: 50%;
            overflow: hidden;
            border: 1.5px solid #fde047;
            flex-shrink: 0;
            background: #0f172a;
        }
        .mobile-opp-info {
            flex: 1;
            min-width: 0;
            line-height: 1.15;
            text-align: left;
        }
        .mobile-opp-name {
            font-size: 0.72rem;
            font-weight: 800;
            color: #f8fafc;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .mobile-opp-sub {
            font-size: 0.64rem;
            color: #94a3b8;
            font-weight: 700;
        }
        .mobile-opp-count {
            flex-shrink: 0;
            background: rgba(255, 255, 255, 0.14);
            color: #fde047;
            font-size: 0.72rem;
            font-weight: 900;
            padding: 2px 6px;
            border-radius: 999px;
            min-width: 24px;
            text-align: center;
        }
        .mobile-opp-count.danger-siren {
            background: linear-gradient(135deg, #ef4444, #b91c1c);
            color: #fff;
            animation: sirenBlink 0.55s infinite alternate;
        }
        .mobile-opp-pass-badge {
            position: absolute;
            top: -5px;
            right: -3px;
            background: #ef4444;
            color: #fff;
            font-size: 0.56rem;
            font-weight: 900;
            padding: 1px 4px;
            border-radius: 4px;
            border: 1px solid #fde047;
            line-height: 1.1;
        }

        /* 本尊精簡狀態條 */
        .mobile-my-status {
            align-items: center;
            justify-content: space-between;
            gap: 6px;
            background: rgba(30, 41, 59, 0.85);
            border: 1.5px solid rgba(255, 255, 255, 0.16);
            border-radius: 10px;
            padding: 4px 8px;
            transition: border-color 0.2s, box-shadow 0.2s;
        }
        .mobile-my-status.my-turn {
            border-color: #fde047;
            box-shadow: 0 0 10px rgba(253, 224, 71, 0.45);
        }
        .mobile-my-left {
            display: flex;
            align-items: center;
            gap: 6px;
            min-width: 0;
        }
        .mobile-my-avatar {
            width: 24px;
            height: 24px;
            border-radius: 50%;
            overflow: hidden;
            border: 1.5px solid #fde047;
            flex-shrink: 0;
        }
        .mobile-my-name {
            font-size: 0.78rem;
            font-weight: 900;
            color: #fff;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .mobile-my-metrics {
            display: flex;
            align-items: center;
            gap: 5px;
            flex-shrink: 0;
            font-size: 0.72rem;
            font-weight: 800;
        }
        .mobile-my-cards-pill {
            background: rgba(251, 191, 36, 0.2);
            color: #fde047;
            border: 1px solid rgba(251, 191, 36, 0.45);
            padding: 1px 6px;
            border-radius: 999px;
        }
        .mobile-my-cards-pill.danger-siren {
            background: linear-gradient(135deg, #ef4444, #b91c1c);
            color: #fff;
            border-color: #fde047;
        }
        .mobile-my-score {
            color: #cbd5e1;
            font-size: 0.7rem;
        }

        /* 桌面輪次提示條 */
        .mobile-turn-pill {
            font-size: 0.76rem;
            font-weight: 900;
            padding: 3px 10px;
            border-radius: 999px;
            background: rgba(15, 23, 42, 0.78);
            border: 1px solid rgba(255, 255, 255, 0.2);
            color: #93c5fd;
            text-align: center;
            max-width: 100%;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .mobile-turn-pill.my-turn {
            background: rgba(234, 179, 8, 0.24);
            border-color: #fde047;
            color: #fde047;
            box-shadow: 0 0 10px rgba(253, 224, 71, 0.35);
        }

        /* 觸控裝置停用 hover 上浮，避免取消選牌後卡住 */
        @media (hover: none) {
            .my-hand-area .card:hover {
                transform: none;
                z-index: auto;
            }
        }

        /* ==========================================
           手機精簡模式共用規則（直向 <= 780px 或 橫向高 <= 520px）
           ========================================== */
        @media (max-width: 780px) and (orientation: portrait),
               (max-height: 520px) and (orientation: landscape) {
            body.in-game .top-header {
                display: none;
            }
            .top-header {
                margin-bottom: 6px;
            }
            h1 {
                font-size: 1.08rem;
            }
            .brand-badge {
                font-size: 0.68rem;
                padding: 2px 7px;
            }
            .lobby-panel {
                padding: 14px;
                border-radius: 14px;
            }
            .hero-grid {
                grid-template-columns: repeat(auto-fill, minmax(92px, 1fr));
                gap: 7px;
                margin-bottom: 12px;
            }
            .hero-pick-avatar {
                width: 48px;
                height: 48px;
            }
            .hero-pick-name { font-size: 0.8rem; }
            .hero-pick-title { font-size: 0.66rem; }

            /* 隱藏桌機 4 張完整席位卡，啟用精簡對手條與本尊狀態 */
            .seat-slot { display: none !important; }
            .mobile-opponents-bar { display: flex; }
            .mobile-my-status { display: flex; }
            .mobile-turn-pill { display: inline-block; }
            .mobile-speech-strip { display: inline-flex; }
            .mobile-only-btn { display: inline-flex; }
            .hand-title-desktop { display: none; }
            .lbl-short { display: inline; }
            .lbl-full { display: none; }

            /* 手機預設收合「提示／重選／排序與牌型說明」區塊，點 🛠️ 才展開 */
            .assist-toolbar {
                display: none;
                margin-top: 4px;
                margin-bottom: 0;
            }
            .player-dashboard.assist-open .assist-toolbar {
                display: flex;
            }
            #btn-toggle-assist.active {
                background: rgba(251, 191, 36, 0.25);
                border-color: #fde047;
                color: #fde047;
            }

            /* 核心區與底部次要／離開區排序 */
            .battle-main-stage { order: 1; }
            .secondary-panel {
                order: 2;
                margin-top: 8px;
                background: rgba(15, 23, 42, 0.72);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 12px;
                padding: 8px;
            }
            .secondary-panel .taunt-bar {
                margin-top: 0;
                padding-top: 0;
                border-top: none;
                gap: 5px;
            }
            .secondary-panel .taunt-chip {
                font-size: 0.72rem;
                padding: 3px 8px;
            }
            .secondary-panel .log-box {
                margin-top: 6px;
                max-height: 82px;
                font-size: 0.74rem;
                padding: 6px 8px;
            }

            /* 等待開局時 room-topbar 留頂部方便看房號；開始對戰／結束後全部移到最下方 */
            .game-panel[data-status="waiting"] .room-topbar {
                order: 0;
                padding-bottom: 6px;
                margin-bottom: 6px;
            }
            .game-panel[data-status="playing"] .room-topbar,
            .game-panel[data-status="finished"] .room-topbar {
                order: 99;
                margin-top: 8px;
                margin-bottom: 0;
                padding: 8px 2px 2px;
                border-bottom: none;
                border-top: 1px dashed rgba(255, 255, 255, 0.18);
                justify-content: center;
                gap: 6px;
            }
            .game-panel[data-status="playing"] #turn-banner-text,
            .game-panel[data-status="finished"] #turn-banner-text {
                display: none;
            }
            .game-panel[data-status="waiting"] .my-hand-area {
                min-height: 40px;
                padding: 6px;
            }

            .room-pill {
                font-size: 0.76rem;
                padding: 4px 9px;
            }
            .owner-banner {
                padding: 3px 9px;
                font-size: 0.74rem;
                gap: 5px;
                max-width: 100%;
            }
            .owner-mini-avatar {
                width: 20px;
                height: 20px;
            }
            .hand-type-chip {
                font-size: 0.68rem;
                padding: 1px 6px;
            }
            .combo-preview-badge {
                font-size: 0.7rem;
                padding: 3px 7px;
                white-space: nowrap;
                overflow: hidden;
                text-overflow: ellipsis;
            }
            .flying-from-tag {
                font-size: 0.68rem;
                padding: 2px 8px;
            }
            .flying-cards-row .card {
                width: 40px;
                height: 58px;
                padding: 2px 3px;
            }
            .flying-cards-row .card-corner { font-size: 0.68rem; }
            .flying-cards-row .card-center-art { font-size: 1rem; }
            .comic-burst {
                font-size: 1.15rem;
                padding: 9px 16px;
                border-width: 3px;
            }
            .toast {
                top: 10px;
                right: 10px;
                left: 10px;
                text-align: center;
                font-size: 0.84rem;
                padding: 8px 12px;
            }
            .summary-modal {
                padding: 14px;
                max-height: 92vh;
                overflow-y: auto;
            }
        }

        /* ==========================================
           手機直向模式（Portrait · 出牌/過牌置於手牌上方 · 小尺寸雙排手牌）
           ========================================== */
        @media (max-width: 780px) and (orientation: portrait) {
            body {
                padding: 4px 6px 18px;
            }
            .container {
                gap: 6px;
            }
            .game-panel {
                padding: 7px;
                border-radius: 14px;
                gap: 0;
            }
            .battle-main-stage {
                display: flex;
                flex-direction: column;
                gap: 5px;
            }
            .casino-arena {
                display: flex;
                flex-direction: column;
                gap: 5px;
                padding: 6px;
                min-height: auto;
                border-width: 3px;
                border-radius: 15px;
            }
            .mobile-opponents-bar {
                display: grid;
                grid-template-columns: repeat(3, minmax(0, 1fr));
                gap: 4px;
                width: 100%;
            }
            .desktop-stage {
                min-height: 118px;
                padding: 19px 6px 6px;
                gap: 4px;
                border-radius: 12px;
                width: 100%;
            }
            .table-cards {
                min-height: 64px;
                gap: 3px;
                flex-wrap: nowrap;
                width: 100%;
            }
            .table-cards .card {
                width: min(44px, calc((100% - 14px) / 5));
                height: auto;
                aspect-ratio: 62 / 88;
                padding: 2px 3px;
                border-radius: 6px;
            }
            .table-cards .card-corner { font-size: 0.72rem; }
            .table-cards .card-center-art { font-size: 1.08rem; }
            .table-cards .card-boss-tag { font-size: 0.44rem; padding: 0 2px; top: 1px; right: 1px; }

            /* 直向操控區：本尊狀態 → 出牌/過牌主按鈕（在手牌上方）→ 精巧雙排手牌 */
            .player-dashboard {
                margin-top: 0;
                padding: 6px;
                border-radius: 14px;
                display: flex;
                flex-direction: column;
                gap: 5px;
            }
            .dashboard-controls-group {
                order: 1;
                display: flex;
                flex-direction: column;
                gap: 4px;
                margin-bottom: 0;
            }
            .assist-toolbar {
                gap: 5px;
                flex-direction: column;
                align-items: stretch;
                background: rgba(2, 6, 23, 0.45);
                padding: 5px 6px;
                border-radius: 9px;
                border: 1px solid rgba(255, 255, 255, 0.1);
            }
            .assist-toolbar .assist-left {
                width: 100%;
            }
            .assist-toolbar .combo-preview-badge {
                display: block;
                width: 100%;
                text-align: center;
            }
            .assist-toolbar .assist-right {
                display: grid;
                grid-template-columns: repeat(3, 1fr);
                gap: 4px;
            }
            .assist-toolbar .btn-sm {
                padding: 5px 4px;
                font-size: 0.72rem;
                justify-content: center;
            }

            /* 出牌／過牌置於手牌上方，點擊超順手 */
            .actions-bar {
                order: 2;
                margin-top: 0;
                gap: 6px;
                flex-wrap: nowrap;
            }
            .actions-bar .btn {
                padding: 8px 10px;
                font-size: 0.88rem;
                justify-content: center;
                border-radius: 9px;
            }
            #btn-play { flex: 1.35; }
            #btn-pass { flex: 1; }
            #btn-start, #btn-rematch-main { flex: 1; }
            #btn-toggle-assist {
                flex: 0 0 auto;
                padding: 8px 9px;
                font-size: 0.78rem;
            }

            /* 直向小尺寸雙排手牌（最多 7 張/排，13 張穩排 7+6） */
            .my-hand-area {
                order: 3;
                display: flex;
                flex-wrap: wrap;
                justify-content: center;
                align-items: flex-end;
                row-gap: 5px;
                column-gap: 3px;
                min-height: 126px;
                padding: 12px 3px 5px;
                border-radius: 10px;
            }
            .my-hand-area .card {
                width: min(42px, calc((100% - 18px) / 7));
                height: auto;
                aspect-ratio: 62 / 88;
                padding: 2px 3px;
                border-radius: 6px;
            }
            .my-hand-area .card-corner { font-size: 0.72rem; }
            .my-hand-area .card-center-art { font-size: 1.05rem; }
            .my-hand-area .card-boss-tag { font-size: 0.44rem; padding: 0 2px; top: 1px; right: 1px; }
            .my-hand-area .card.selected {
                transform: translateY(-10px) scale(1.04);
                z-index: 12;
            }
        }

        /* ==========================================
           手機橫向模式（Landscape · 三欄上舞台＋小尺寸單排全寬手牌）
           ========================================== */
        @media (max-height: 520px) and (orientation: landscape) {
            body {
                padding: 4px 8px 14px;
            }
            .container {
                max-width: 100%;
                gap: 6px;
            }
            .game-panel {
                padding: 6px 8px;
                border-radius: 14px;
            }
            .battle-main-stage {
                display: grid;
                grid-template-columns: 136px 1fr 154px;
                grid-template-rows: auto auto auto;
                grid-template-areas:
                    "opponents stage ctrltop"
                    "opponents stage ctrlact"
                    "hand hand hand";
                gap: 5px;
                align-items: stretch;
            }
            .casino-arena {
                display: contents;
            }
            .mobile-opponents-bar {
                grid-area: opponents;
                display: flex;
                flex-direction: column;
                justify-content: center;
                gap: 4px;
                background: rgba(7, 40, 18, 0.72);
                border: 1.5px solid rgba(251, 191, 36, 0.35);
                border-radius: 12px;
                padding: 5px;
            }
            .desktop-stage {
                grid-area: stage;
                min-height: 122px;
                padding: 18px 8px 6px;
                gap: 4px;
                border-radius: 14px;
                background: radial-gradient(ellipse at center, #1b7a3d 0%, #0d4a22 62%, #072812 100%);
                border: 3px solid #451a03;
                outline: 1.5px solid rgba(251, 191, 36, 0.45);
                box-shadow: inset 0 0 28px rgba(0,0,0,0.55);
            }
            .table-cards {
                min-height: 62px;
                gap: 3px;
                flex-wrap: nowrap;
            }
            .table-cards .card {
                width: 42px;
                height: 60px;
                padding: 2px 3px;
                border-radius: 6px;
            }
            .table-cards .card-corner { font-size: 0.7rem; }
            .table-cards .card-center-art { font-size: 1.05rem; }
            .table-cards .card-boss-tag { font-size: 0.42rem; padding: 0 2px; top: 1px; right: 1px; }

            .player-dashboard {
                display: contents;
            }
            .dashboard-controls-group {
                grid-area: ctrltop;
                display: flex;
                flex-direction: column;
                justify-content: center;
                gap: 4px;
                background: rgba(15, 23, 42, 0.86);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 12px 12px 6px 6px;
                padding: 5px 6px;
            }
            .mobile-my-status {
                padding: 3px 5px;
                border-radius: 8px;
            }
            .mobile-my-avatar { width: 20px; height: 20px; }
            .mobile-my-name { font-size: 0.7rem; max-width: 56px; }
            .mobile-my-score { display: none; }

            .assist-toolbar {
                margin-top: 2px;
                margin-bottom: 0;
                flex-direction: column;
                align-items: stretch;
                gap: 4px;
            }
            .assist-toolbar .assist-left { width: 100%; }
            .assist-toolbar .combo-preview-badge {
                display: block;
                width: 100%;
                text-align: center;
                font-size: 0.66rem;
                padding: 2px 5px;
            }
            .assist-toolbar .assist-right {
                display: grid;
                grid-template-columns: repeat(3, 1fr);
                gap: 3px;
            }
            .assist-toolbar .btn-sm {
                padding: 4px 2px;
                font-size: 0.64rem;
                justify-content: center;
                white-space: nowrap;
            }

            .actions-bar {
                grid-area: ctrlact;
                margin-top: 0;
                display: flex;
                flex-direction: column;
                justify-content: center;
                gap: 4px;
                background: rgba(15, 23, 42, 0.86);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 6px 6px 12px 12px;
                padding: 5px 6px;
            }
            .actions-bar .btn {
                width: 100%;
                justify-content: center;
                padding: 6px 6px;
                font-size: 0.8rem;
                border-radius: 8px;
            }
            #btn-toggle-assist {
                padding: 4px 6px;
                font-size: 0.7rem;
            }

            /* 橫向小尺寸單排手牌（全寬重疊式，13 張一次排開免換行） */
            .my-hand-area {
                grid-area: hand;
                display: flex;
                flex-wrap: nowrap;
                justify-content: center;
                align-items: flex-end;
                gap: 0;
                min-height: 84px;
                padding: 13px 8px 4px;
                overflow-x: auto;
                background: rgba(0, 0, 0, 0.35);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 12px;
            }
            .my-hand-area .card {
                flex: 0 0 auto;
                width: clamp(40px, 6.2vw, 50px);
                height: clamp(58px, 8.8vw, 72px);
                padding: 2px 4px;
                border-radius: 7px;
            }
            .my-hand-area .card + .card {
                margin-left: clamp(-10px, -0.8vw, -2px);
            }
            .my-hand-area .card-corner { font-size: 0.72rem; }
            .my-hand-area .card-center-art { font-size: 1.08rem; }
            .my-hand-area .card-boss-tag { font-size: 0.44rem; padding: 0 2px; top: 1px; right: 1px; }
            .my-hand-area .card.selected {
                transform: translateY(-12px) scale(1.05);
                z-index: 20;
            }
        }

        /* 頭像圖片統一自適應填滿 */
        .hero-icon-img {
            width: 100%;
            height: 100%;
            object-fit: contain;
            display: block;
            padding: 2px;
        }
        .mobile-inline-combo {
            display: none;
            font-size: 0.68rem;
            font-weight: 800;
            padding: 1px 6px;
            border-radius: 999px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            max-width: 140px;
        }
        .mobile-inline-combo.valid {
            display: inline-block;
            background: rgba(34, 197, 94, 0.25);
            border: 1px solid #4ade80;
            color: #86efac;
        }
        .mobile-inline-combo.invalid {
            display: inline-block;
            background: rgba(239, 68, 68, 0.25);
            border: 1px solid #f87171;
            color: #fca5a5;
        }
    </style>
</head>
<body>

    <div id="fx-layer"></div>
    <div id="toast" class="toast">提示訊息</div>

    <div class="top-header">
        <div class="brand-title">
            <span class="brand-badge">HERO ARENA</span>
            <h1>台灣大老二：超級英雄爆笑對戰</h1>
        </div>
        <div style="display:flex; gap:8px; align-items:center;">
            <button id="btn-sound" class="btn btn-secondary btn-sm" onclick="toggleSound()">🔊 音效：開</button>
        </div>
    </div>

    <div class="container">
        <!-- 房間大廳與英雄選角 -->
        <div id="lobby-panel" class="lobby-panel">
            <h2 style="font-size: 1.25rem; color: #fde047; margin-bottom: 4px;">🦸 步驟 1：選擇你的出戰超級英雄</h2>
            <p class="lobby-subtitle">每位英雄都有專屬漫畫頭像、爆笑嗆聲台詞與桌面飛牌特效！</p>

            <div id="hero-picker-grid" class="hero-grid"></div>

            <div class="lobby-form">
                <input type="text" id="nickname-input" class="styled-input" placeholder="輸入英雄暱稱" value="超人賭神">
                <input type="text" id="room-input" class="styled-input" placeholder="房號 (留空自動開新房)">
                <button class="btn btn-green" onclick="startSingleGame()">⚡ 單人英雄開戰 (AI 秒配)</button>
                <button class="btn" onclick="joinOrCreateRoom()">🏠 建立 / 加入多人房間</button>
            </div>
        </div>

        <!-- 遊戲主舞台 -->
        <div id="game-panel" class="game-panel hidden" data-status="waiting">
            <div class="room-topbar">
                <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap; justify-content:center;">
                    <span id="room-info-text" class="room-pill">房號: ----</span>
                    <span id="turn-banner-text" style="font-weight:900; font-size:0.92rem; color:#86efac;">準備開戰</span>
                </div>
                <div style="display:flex; gap:6px; flex-wrap:wrap; justify-content:center;">
                    <button class="btn btn-secondary btn-sm" onclick="copyRoomLink()">📋 複製房號</button>
                    <button id="btn-sound-room" class="btn btn-secondary btn-sm mobile-only-btn" onclick="toggleSound()">🔊 音效</button>
                    <button id="btn-rematch-top" class="btn btn-green btn-sm" style="display:none;" onclick="restartRoomGame()">🔄 再來一局</button>
                    <button class="btn btn-danger btn-sm" onclick="leaveRoom()">🚪 離開房間</button>
                </div>
            </div>

            <!-- 核心對戰舞台（桌機垂直排；手機直向單屏精簡；手機橫向三欄＋單排手牌） -->
            <div class="battle-main-stage">
                <!-- 四家方位牌桌 (桌機完整四席；手機隱藏四席並改顯示精簡對手條＋中央桌面) -->
                <div id="casino-arena" class="casino-arena">
                    <div id="mobile-opponents-bar" class="mobile-opponents-bar" aria-label="對手狀態"></div>
                    <div id="seat-top" class="seat-slot seat-top"></div>
                    <div id="seat-left" class="seat-slot seat-left"></div>

                    <!-- 中央桌面舞台 -->
                    <div id="desktop-stage" class="desktop-stage">
                        <div id="mobile-speech-strip" class="mobile-speech-strip"></div>
                        <div id="owner-banner" class="owner-banner">
                            <span>🃏 等待英雄出牌</span>
                        </div>
                        <div id="table-cards" class="table-cards">
                            <span style="color: rgba(255,255,255,0.5); font-weight:700;">自由出牌桌面</span>
                        </div>
                        <div id="mobile-turn-pill" class="mobile-turn-pill">準備開戰</div>
                    </div>

                    <div id="seat-right" class="seat-slot seat-right"></div>
                    <div id="seat-bottom" class="seat-slot seat-bottom"></div>
                </div>

                <!-- 玩家智慧操控區 -->
                <div id="player-dashboard" class="player-dashboard">
                    <div class="dashboard-controls-group">
                        <div id="mobile-my-status" class="mobile-my-status"></div>
                        <div class="assist-toolbar">
                            <div class="assist-left" style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                                <span class="hand-title-desktop" style="font-weight:900; color:#fde047;">🎴 我的手牌</span>
                                <span id="combo-preview" class="combo-preview-badge">點擊撲克牌選取組合</span>
                            </div>
                            <div class="assist-right" style="display:flex; gap:6px; flex-wrap:wrap;">
                                <button class="btn btn-blue btn-sm" onclick="requestSmartHint()"><span class="lbl-full">💡 提示出牌</span><span class="lbl-short">💡提示</span></button>
                                <button class="btn btn-secondary btn-sm" onclick="clearSelection()"><span class="lbl-full">🧹 重選</span><span class="lbl-short">🧹重選</span></button>
                                <button id="btn-sort-mode" class="btn btn-secondary btn-sm" onclick="toggleSortMode()"><span class="lbl-full">🔀 排序：點數</span><span class="lbl-short">🔀點數</span></button>
                            </div>
                        </div>
                    </div>

                    <div id="my-hand-area" class="my-hand-area"></div>

                    <div class="actions-bar">
                        <button id="btn-start" class="btn btn-green" style="display:none;" onclick="startRoomGame()"><span class="lbl-full">🎬 開始遊戲 (不足自動補 AI 英雄)</span><span class="lbl-short">🎬 開始遊戲</span></button>
                        <button id="btn-play" class="btn" onclick="playSelectedCards()">🚀 出牌！</button>
                        <button id="btn-pass" class="btn btn-danger" onclick="passTurn()"><span class="lbl-full">💨 過牌 (Pass)</span><span class="lbl-short">💨 過牌</span></button>
                        <button id="btn-rematch-main" class="btn btn-green" style="display:none;" onclick="restartRoomGame()"><span class="lbl-full">🔄 原班英雄再戰一局！</span><span class="lbl-short">🔄 再來一局</span></button>
                        <button id="btn-toggle-assist" class="btn btn-secondary btn-sm mobile-only-btn" onclick="toggleMobileAssist()" title="展開/收合提示與排序工具">🛠️ 工具</button>
                    </div>
                </div>
            </div>

            <!-- 次要互動與戰況紀錄（手機版開局後置於核心手牌與主操作之下，緊鄰最底離開區） -->
            <div class="secondary-panel">
                <!-- 爆笑嗆聲快捷列 -->
                <div class="taunt-bar">
                    <span style="font-size:0.78rem; color:#94a3b8; align-self:center;">💬 趣味嗆聲：</span>
                    <button class="taunt-chip" onclick="sendTaunt('bring_it')">🦸 放馬過來</button>
                    <button class="taunt-chip" onclick="sendTaunt('rich_bomb')">🦇 我有鐵支</button>
                    <button class="taunt-chip" onclick="sendTaunt('mercy')">😱 手下留情</button>
                    <button class="taunt-chip" onclick="sendTaunt('hurry')">⚡ 快點出牌</button>
                    <button class="taunt-chip" onclick="sendTaunt('thanks')">🃏 謝謝過牌</button>
                    <button class="taunt-chip" onclick="sendTaunt('siren')">🚨 全場戒備</button>
                </div>

                <div id="log-box" class="log-box">
                    [系統] 歡迎來到超級英雄大老二賭桌！支援 A-2-3-4-5、2-3-4-5-6 順子與鐵支/同花順轟炸！
                </div>
            </div>
        </div>
    </div>

    <!-- 局末爆笑結算戰報彈窗 -->
    <div id="summary-modal-backdrop" class="summary-modal-backdrop">
        <div class="summary-modal">
            <div id="summary-hero-avatar" style="width:78px; height:78px; margin:0 auto 8px; border-radius:50%; overflow:hidden; border:3px solid #fde047; background:#0f172a;"></div>
            <h2 id="summary-title" style="color:#fde047; font-size:1.45rem; margin-bottom:4px;">🎉 本局勝負揭曉！</h2>
            <p id="summary-subtitle" style="color:#cbd5e1; font-size:0.9rem; margin-bottom:14px;"></p>
            <div id="summary-list" style="margin-bottom:16px;"></div>
            <div style="display:flex; gap:10px; justify-content:center; flex-wrap:wrap;">
                <button class="btn btn-green" onclick="restartRoomGame()">🔄 再來一局</button>
                <button class="btn btn-secondary" onclick="closeSummaryModal()">👀 查看桌面</button>
            </div>
        </div>
    </div>

    <!-- 手機版：點擊對手膠囊查看完整戰績浮層 -->
    <div id="opponents-modal-backdrop" class="summary-modal-backdrop" onclick="if (event.target === this) closeOpponentsModal()">
        <div class="summary-modal">
            <h2 style="color:#fde047; font-size:1.2rem; margin-bottom:10px;">👥 全場英雄即時狀態</h2>
            <div id="opponents-modal-list" style="margin-bottom:14px;"></div>
            <button class="btn btn-secondary" onclick="closeOpponentsModal()">✕ 關閉</button>
        </div>
    </div>

<script>
    // ==========================================
    // 1. 高解析轉換 WebP 英雄與橘貓頭像庫（由 Google Drive icons 裁切優化）
    // ==========================================
    const HERO_CATALOG = [
        { id: 'superman',         name: '超人克拉克', title: '氪星牌神',       defaultNick: '超人克拉克', icon: '/assets/icons/superman.webp' },
        { id: 'batman',           name: '蝙蝠俠老布', title: '高譚暗夜賭王',   defaultNick: '蝙蝠俠老布', icon: '/assets/icons/batman.webp' },
        { id: 'wonder',           name: '神力女超人', title: '亞馬遜戰神',     defaultNick: '神力女超人', icon: '/assets/icons/wonder.webp' },
        { id: 'flash',            name: '閃電快手巴里', title: '神速力快手',   defaultNick: '閃電巴里',   icon: '/assets/icons/flash.webp' },
        { id: 'archer',           name: '綠箭神射手', title: '百步穿楊牌俠',   defaultNick: '綠箭神射手', icon: '/assets/icons/archer.webp' },
        { id: 'knight',           name: '鐵甲聖盾騎', title: '不屈銅牆鐵壁',   defaultNick: '鐵甲聖盾騎', icon: '/assets/icons/knight.webp' },
        { id: 'mage',             name: '奧術大法師', title: '預言算牌宗師',   defaultNick: '奧術大法師', icon: '/assets/icons/mage.webp' },
        { id: 'paladin',          name: '聖光大天使', title: '天界降臨戰神',   defaultNick: '聖光大天使', icon: '/assets/icons/paladin.webp' },
        { id: 'cat_garen',        name: '橘貓蓋倫',   title: '德瑪西亞巨劍喵', defaultNick: '橘貓蓋倫',   icon: '/assets/icons/cat_garen.webp' },
        { id: 'cat_lee_sin',      name: '橘貓李星',   title: '氣功盲僧飛踢喵', defaultNick: '橘貓李星',   icon: '/assets/icons/cat_lee_sin.webp' },
        { id: 'cat_teemo',        name: '橘貓提摩',   title: '毒蘑菇吹箭喵',   defaultNick: '橘貓提摩',   icon: '/assets/icons/cat_teemo.webp' },
        { id: 'cat_royal_knight', name: '皇家騎士貓', title: '閃亮大眼守衛喵', defaultNick: '皇家騎士貓', icon: '/assets/icons/cat_royal_knight.webp' },
        { id: 'cat_monk',         name: '功夫武僧貓', title: '如來神掌橘貓',   defaultNick: '功夫武僧貓', icon: '/assets/icons/cat_monk.webp' },
        { id: 'cat_scout_ranger', name: '斥候巡林貓', title: '偵查算牌小橘貓', defaultNick: '斥候巡林貓', icon: '/assets/icons/cat_scout_ranger.webp' },
    ];

    const HERO_MAP = Object.fromEntries(HERO_CATALOG.map(h => [h.id, h]));

    // ==========================================
    // 2. Web Audio API 合成音效引擎 (免外部音檔)
    // ==========================================
    let soundEnabled = true;
    let audioCtx = null;

    function getAudioCtx() {
        if (!soundEnabled) return null;
        if (!audioCtx) {
            const Ctx = window.AudioContext || window.webkitAudioContext;
            if (Ctx) audioCtx = new Ctx();
        }
        if (audioCtx && audioCtx.state === 'suspended') audioCtx.resume();
        return audioCtx;
    }

    function playSfx(kind) {
        const ctx = getAudioCtx();
        if (!ctx) return;
        const now = ctx.currentTime;
        if (kind === 'select') {
            const osc = ctx.createOscillator();
            const g = ctx.createGain();
            osc.type = 'triangle';
            osc.frequency.setValueAtTime(520, now);
            osc.frequency.exponentialRampToValueAtTime(760, now + 0.05);
            g.gain.setValueAtTime(0.08, now);
            g.gain.exponentialRampToValueAtTime(0.001, now + 0.06);
            osc.connect(g).connect(ctx.destination);
            osc.start(now); osc.stop(now + 0.06);
        } else if (kind === 'card') {
            const osc = ctx.createOscillator();
            const g = ctx.createGain();
            osc.type = 'sine';
            osc.frequency.setValueAtTime(340, now);
            osc.frequency.exponentialRampToValueAtTime(140, now + 0.14);
            g.gain.setValueAtTime(0.18, now);
            g.gain.exponentialRampToValueAtTime(0.001, now + 0.15);
            osc.connect(g).connect(ctx.destination);
            osc.start(now); osc.stop(now + 0.15);
        } else if (kind === 'bomb') {
            [180, 270, 360, 540].forEach((freq, i) => {
                const osc = ctx.createOscillator();
                const g = ctx.createGain();
                osc.type = 'sawtooth';
                osc.frequency.setValueAtTime(freq, now + i * 0.04);
                osc.frequency.exponentialRampToValueAtTime(freq * 1.45, now + 0.35);
                g.gain.setValueAtTime(0.12, now + i * 0.04);
                g.gain.exponentialRampToValueAtTime(0.001, now + 0.42);
                osc.connect(g).connect(ctx.destination);
                osc.start(now + i * 0.04); osc.stop(now + 0.43);
            });
        } else if (kind === 'pass') {
            const osc = ctx.createOscillator();
            const g = ctx.createGain();
            osc.type = 'sine';
            osc.frequency.setValueAtTime(240, now);
            osc.frequency.exponentialRampToValueAtTime(160, now + 0.09);
            g.gain.setValueAtTime(0.1, now);
            g.gain.exponentialRampToValueAtTime(0.001, now + 0.1);
            osc.connect(g).connect(ctx.destination);
            osc.start(now); osc.stop(now + 0.1);
        } else if (kind === 'win') {
            [523.25, 659.25, 783.99, 1046.5].forEach((freq, i) => {
                const osc = ctx.createOscillator();
                const g = ctx.createGain();
                osc.type = 'triangle';
                osc.frequency.setValueAtTime(freq, now + i * 0.11);
                g.gain.setValueAtTime(0.15, now + i * 0.11);
                g.gain.exponentialRampToValueAtTime(0.001, now + i * 0.11 + 0.28);
                osc.connect(g).connect(ctx.destination);
                osc.start(now + i * 0.11); osc.stop(now + i * 0.11 + 0.3);
            });
        }
    }

    function toggleSound() {
        soundEnabled = !soundEnabled;
        document.getElementById('btn-sound').innerText = soundEnabled ? '🔊 音效：開' : '🔇 音效：關';
        const roomSoundBtn = document.getElementById('btn-sound-room');
        if (roomSoundBtn) roomSoundBtn.innerText = soundEnabled ? '🔊 音效' : '🔇 靜音';
    }

    // ==========================================
    // 3. 遊戲前端狀態與無閃爍渲染引擎
    // ==========================================
    let selectedAvatar = sessionStorage.getItem('bigtwo_avatar') || 'superman';
    if (!HERO_MAP[selectedAvatar]) {
        selectedAvatar = 'superman';
        sessionStorage.setItem('bigtwo_avatar', selectedAvatar);
    }
    let currentRoomId = sessionStorage.getItem('bigtwo_room_id') || null;
    let currentPlayerId = sessionStorage.getItem('bigtwo_player_id') || null;

    let selectedCards = new Set();
    let cachedHand = [];
    let lastHandSignature = '';
    let sortMode = 'rank'; // 'rank' | 'suit'
    let hintCycleIndex = 0;

    let pollTimer = null;
    let isPolling = false;
    let isSubmitting = false;

    let latestServerState = null;
    let lastPlayedActionSeq = -1;
    let animationQueue = [];
    let isAnimatingQueue = false;
    let lastShownSummaryRound = -1;
    let bubbleTimers = {};
    let activeBubbles = {}; // playerId -> { text, expiresAt }
    let mobileSpeechTimer = null;

    const RANK_VAL = {'3':1,'4':2,'5':3,'6':4,'7':5,'8':6,'9':7,'10':8,'J':9,'Q':10,'K':11,'A':12,'2':13};
    const SUIT_VAL = {'C':1,'D':2,'H':3,'S':4};

    function initHeroPicker() {
        const grid = document.getElementById('hero-picker-grid');
        grid.innerHTML = HERO_CATALOG.map(h => `
            <div class="hero-pick-card ${h.id === selectedAvatar ? 'active' : ''}" data-hero="${h.id}" onclick="selectHero('${h.id}')">
                <div class="hero-pick-avatar">${getHeroSvg(h.id)}</div>
                <div class="hero-pick-name">${h.name}</div>
                <div class="hero-pick-title">${h.title}</div>
            </div>
        `).join('');
    }

    function selectHero(heroId) {
        if (!HERO_MAP[heroId]) return;
        selectedAvatar = heroId;
        sessionStorage.setItem('bigtwo_avatar', heroId);
        playSfx('select');
        document.querySelectorAll('.hero-pick-card').forEach(el => {
            el.classList.toggle('active', el.dataset.hero === heroId);
        });
        const nickInput = document.getElementById('nickname-input');
        const defaultNicks = HERO_CATALOG.map(h => h.defaultNick).concat(['超人賭神', '賭神', '玩家', '蜘蛛小子', '鋼鐵東尼', '死侍韋德', '小丑傑克']);
        if (defaultNicks.includes(nickInput.value.trim())) {
            nickInput.value = HERO_MAP[heroId].defaultNick;
        }
    }

    function getHeroSvg(avatarId) {
        const hero = HERO_MAP[avatarId] || HERO_MAP['superman'];
        return `<img class="hero-icon-img" src="${hero.icon}" alt="${escapeHtml(hero.name)}" decoding="async">`;
    }

    function toggleMobileAssist() {
        const dash = document.getElementById('player-dashboard');
        const btn = document.getElementById('btn-toggle-assist');
        if (!dash) return;
        const isOpen = dash.classList.toggle('assist-open');
        if (btn) {
            btn.classList.toggle('active', isOpen);
            btn.innerText = isOpen ? '✕ 收起' : '🛠️ 工具';
        }
    }

    function showToast(msg, bgColor = '#dc2626') {
        const t = document.getElementById('toast');
        t.style.background = bgColor;
        t.innerText = msg;
        t.classList.add('show');
        clearTimeout(t._timer);
        t._timer = setTimeout(() => t.classList.remove('show'), 2800);
    }

    async function apiPost(url, data) {
        const res = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        const json = await res.json();
        if (!res.ok) throw new Error(json.error || '操作失敗');
        return json;
    }

    async function startSingleGame() {
        if (isSubmitting) return;
        isSubmitting = true;
        const nickname = document.getElementById('nickname-input').value.trim() || HERO_MAP[selectedAvatar].defaultNick;
        try {
            const res = await apiPost('/api/single/start', { nickname, avatar: selectedAvatar });
            resetClientSessionState();
            setCredentials(res.room_id, res.player_id);
            enterGameUI();
            await pollState(true);
        } catch (err) {
            showToast(err.message);
        } finally {
            isSubmitting = false;
        }
    }

    async function joinOrCreateRoom() {
        if (isSubmitting) return;
        isSubmitting = true;
        const nickname = document.getElementById('nickname-input').value.trim() || HERO_MAP[selectedAvatar].defaultNick;
        const roomId = document.getElementById('room-input').value.trim();
        try {
            const res = await apiPost('/api/room/join', { room_id: roomId, nickname, avatar: selectedAvatar });
            resetClientSessionState();
            setCredentials(res.room_id, res.player_id);
            enterGameUI();
            await pollState(true);
        } catch (err) {
            showToast(err.message);
        } finally {
            isSubmitting = false;
        }
    }

    async function startRoomGame() {
        try {
            const state = await apiPost('/api/room/start', { room_id: currentRoomId, player_id: currentPlayerId });
            ingestServerState(state);
        } catch (err) {
            showToast(err.message);
        }
    }

    async function restartRoomGame() {
        closeSummaryModal();
        try {
            selectedCards.clear();
            lastHandSignature = '';
            const state = await apiPost('/api/room/restart', { room_id: currentRoomId, player_id: currentPlayerId });
            ingestServerState(state);
            showToast('🎬 新的一局開戰啦！', '#15803d');
        } catch (err) {
            showToast(err.message);
        }
    }

    async function playSelectedCards() {
        if (isSubmitting) return;
        if (selectedCards.size === 0) {
            showToast('請先點選手牌再出牌！');
            return;
        }
        isSubmitting = true;
        try {
            const cardsToPlay = Array.from(selectedCards);
            const state = await apiPost('/api/room/play', {
                room_id: currentRoomId,
                player_id: currentPlayerId,
                cards: cardsToPlay
            });
            selectedCards.clear();
            hintCycleIndex = 0;
            updateComboPreview();
            ingestServerState(state);
        } catch (err) {
            showToast(err.message);
        } finally {
            isSubmitting = false;
        }
    }

    async function passTurn() {
        if (isSubmitting) return;
        isSubmitting = true;
        try {
            const state = await apiPost('/api/room/pass', {
                room_id: currentRoomId,
                player_id: currentPlayerId
            });
            selectedCards.clear();
            hintCycleIndex = 0;
            updateComboPreview();
            ingestServerState(state);
        } catch (err) {
            showToast(err.message);
        } finally {
            isSubmitting = false;
        }
    }

    async function sendTaunt(tauntId) {
        if (!currentRoomId || !currentPlayerId) return;
        try {
            const state = await apiPost('/api/room/taunt', {
                room_id: currentRoomId,
                player_id: currentPlayerId,
                taunt_id: tauntId
            });
            ingestServerState(state);
        } catch (err) {}
    }

    async function requestSmartHint() {
        if (!currentRoomId || !currentPlayerId) return;
        try {
            const res = await fetch(`/api/room/hint?room_id=${encodeURIComponent(currentRoomId)}&player_id=${encodeURIComponent(currentPlayerId)}&idx=${hintCycleIndex}`);
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || '無法取得提示');
            if (data.plays_count === 0) {
                selectedCards.clear();
                syncHandSelectionDOM();
                showToast('💡 目前沒有可壓過桌面的牌，建議點選「過牌 (Pass)」！', '#2563eb');
                return;
            }
            hintCycleIndex = (hintCycleIndex + 1) % data.plays_count;
            selectedCards = new Set(data.recommended);
            playSfx('select');
            syncHandSelectionDOM();
            updateComboPreview();
        } catch (err) {
            showToast(err.message);
        }
    }

    function clearSelection() {
        selectedCards.clear();
        playSfx('select');
        syncHandSelectionDOM();
        updateComboPreview();
    }

    function toggleSortMode() {
        sortMode = (sortMode === 'rank') ? 'suit' : 'rank';
        const btn = document.getElementById('btn-sort-mode');
        btn.innerHTML = sortMode === 'rank'
            ? '<span class="lbl-full">🔀 排序：點數</span><span class="lbl-short">🔀點數</span>'
            : '<span class="lbl-full">🔀 排序：花色</span><span class="lbl-short">🔀花色</span>';
        sortCachedHand();
        renderHandDOM();
    }

    function sortCachedHand() {
        cachedHand.sort((a, b) => {
            const ra = RANK_VAL[a.slice(0, -1)] || 0;
            const rb = RANK_VAL[b.slice(0, -1)] || 0;
            const sa = SUIT_VAL[a.slice(-1)] || 0;
            const sb = SUIT_VAL[b.slice(-1)] || 0;
            if (sortMode === 'suit') {
                if (sa !== sb) return sa - sb;
                return ra - rb;
            }
            if (ra !== rb) return ra - rb;
            return sa - sb;
        });
    }

    function resetClientSessionState() {
        selectedCards.clear();
        cachedHand = [];
        lastHandSignature = '';
        lastPlayedActionSeq = -1;
        animationQueue = [];
        isAnimatingQueue = false;
        lastShownSummaryRound = -1;
        activeBubbles = {};
        clearTimeout(mobileSpeechTimer);
        const strip = document.getElementById('mobile-speech-strip');
        if (strip) strip.classList.remove('visible');
        closeSummaryModal();
        closeOpponentsModal();
    }

    function leaveRoom() {
        sessionStorage.removeItem('bigtwo_room_id');
        sessionStorage.removeItem('bigtwo_player_id');
        currentRoomId = null;
        currentPlayerId = null;
        if (pollTimer) {
            clearInterval(pollTimer);
            pollTimer = null;
        }
        resetClientSessionState();
        document.body.classList.remove('in-game');
        const gamePanel = document.getElementById('game-panel');
        gamePanel.classList.add('hidden');
        gamePanel.dataset.status = 'waiting';
        document.getElementById('lobby-panel').style.display = 'block';
    }

    function setCredentials(roomId, playerId) {
        currentRoomId = roomId;
        currentPlayerId = playerId;
        sessionStorage.setItem('bigtwo_room_id', roomId);
        sessionStorage.setItem('bigtwo_player_id', playerId);
    }

    function enterGameUI() {
        document.body.classList.add('in-game');
        document.getElementById('lobby-panel').style.display = 'none';
        document.getElementById('game-panel').classList.remove('hidden');
        if (pollTimer) clearInterval(pollTimer);
        pollTimer = setInterval(() => pollState(false), 1400);
    }

    async function pollState(isInitial = false) {
        if (!currentRoomId || !currentPlayerId || isPolling) return;
        isPolling = true;
        try {
            const res = await fetch(`/api/room/state?room_id=${encodeURIComponent(currentRoomId)}&player_id=${encodeURIComponent(currentPlayerId)}`);
            if (!res.ok) {
                if (res.status === 400) {
                    leaveRoom();
                    showToast('房間已結束或失效，請重新開局');
                }
                return;
            }
            const state = await res.json();
            ingestServerState(state, isInitial);
        } catch (e) {
        } finally {
            isPolling = false;
        }
    }

    // ==========================================
    // 4. 依序演出佇列 & 「從誰飛到桌面」飛牌動畫
    // ==========================================
    function ingestServerState(state, isInitial = false) {
        latestServerState = state;

        // 首次載入時同步基準 seq，若開局 AI 已先出牌也播放最後幾步讓玩家看清楚！
        if (lastPlayedActionSeq < 0) {
            const recent = state.recent_actions || [];
            if (isInitial && recent.length > 0) {
                const startFrom = Math.max(0, recent.length - 4);
                lastPlayedActionSeq = startFrom > 0 ? recent[startFrom - 1].seq : 0;
            } else {
                lastPlayedActionSeq = state.action_seq || 0;
            }
        }

        // 先確保四方英雄座位已渲染，飛牌動畫才能抓到準確座標！
        renderSeats(state, null);
        syncHandFromState(state);
        updateControlsAndLogs(state);

        const unseen = (state.recent_actions || []).filter(a => a.seq > lastPlayedActionSeq);
        if (unseen.length > 0) {
            unseen.forEach(a => {
                lastPlayedActionSeq = Math.max(lastPlayedActionSeq, a.seq);
                animationQueue.push(a);
            });
            processAnimationQueue();
        } else if (!isAnimatingQueue) {
            renderDesktopFinal(state);
            checkRoundSummaryModal(state);
        }
    }

    async function processAnimationQueue() {
        if (isAnimatingQueue) return;
        isAnimatingQueue = true;

        while (animationQueue.length > 0) {
            const act = animationQueue.shift();
            const fastMode = animationQueue.length >= 4;
            const stepDelay = fastMode ? 340 : 580;

            if (act.type === 'play') {
                renderSeats(latestServerState, act.player_id);
                if (act.quote) showSpeechBubble(act.player_id, act.quote);
                await animateCardsFromPlayerToDesktop(act, fastMode);
                renderDesktopActionSnapshot(act);
                if (act.is_big) {
                    playSfx('bomb');
                    triggerComicBurst(act);
                } else {
                    playSfx('card');
                }
                await sleep(stepDelay);
            } else if (act.type === 'pass') {
                renderSeats(latestServerState, act.player_id, act.player_id);
                playSfx('pass');
                if (act.quote) showSpeechBubble(act.player_id, act.quote);
                await sleep(fastMode ? 240 : 420);
            } else if (act.type === 'clear') {
                renderDesktopCleared(act);
                await sleep(fastMode ? 220 : 380);
            } else if (act.type === 'taunt') {
                playSfx('select');
                if (act.quote) showSpeechBubble(act.player_id, act.quote, 3600);
            } else if (act.type === 'win') {
                playSfx('win');
                if (act.quote) showSpeechBubble(act.player_id, act.quote, 4500);
            }
        }

        isAnimatingQueue = false;
        if (latestServerState) {
            renderSeats(latestServerState, null);
            renderDesktopFinal(latestServerState);
            updateControlsAndLogs(latestServerState);
            checkRoundSummaryModal(latestServerState);
        }
    }

    function sleep(ms) {
        return new Promise(r => setTimeout(r, ms));
    }

    function isMobileCompactMode() {
        return window.matchMedia('(max-width: 780px) and (orientation: portrait), (max-height: 520px) and (orientation: landscape)').matches;
    }

    function getSeatDirectionLabel(playerId) {
        const seatEl = document.getElementById(`seat-card-${playerId}`);
        if (!seatEl) return '';
        return seatEl.dataset.dirlabel || '';
    }

    function animateCardsFromPlayerToDesktop(act, fastMode = false) {
        return new Promise(resolve => {
            const fxLayer = document.getElementById('fx-layer');
            let sourceEl = null;
            if (isMobileCompactMode()) {
                sourceEl = (act.player_id === currentPlayerId)
                    ? (document.getElementById('my-hand-area') || document.getElementById('mobile-my-status'))
                    : document.getElementById(`mobile-opp-${act.player_id}`);
            } else {
                sourceEl = document.getElementById(`seat-card-${act.player_id}`);
            }
            const targetEl = document.getElementById('table-cards');
            if (!sourceEl || !targetEl) {
                resolve();
                return;
            }

            const sRect = sourceEl.getBoundingClientRect();
            const tRect = targetEl.getBoundingClientRect();
            if ((sRect.width === 0 && sRect.height === 0) || (tRect.width === 0 && tRect.height === 0)) {
                resolve();
                return;
            }
            const startX = sRect.left + sRect.width / 2;
            const startY = sRect.top + sRect.height / 2;
            const endX = tRect.left + tRect.width / 2;
            const endY = tRect.top + tRect.height / 2;

            const dirLabel = getSeatDirectionLabel(act.player_id);
            const group = document.createElement('div');
            group.className = 'flying-card-group';
            const durationMs = fastMode ? 320 : 500;
            group.style.transitionDuration = `${durationMs}ms`;

            group.innerHTML = `
                <div class="flying-from-tag">${dirLabel ? dirLabel + ' · ' : ''}${escapeHtml(act.nickname)} 出牌！【${escapeHtml(act.hand_label)}】</div>
                <div class="flying-cards-row">${(act.cards || []).map(c => renderCardHtml(c, false, '')).join('')}</div>
            `;
            fxLayer.appendChild(group);

            const gRect = group.getBoundingClientRect();
            const initLeft = startX - gRect.width / 2;
            const initTop = startY - gRect.height / 2;
            const dx = endX - startX;
            const dy = endY - startY;

            group.style.left = `${initLeft}px`;
            group.style.top = `${initTop}px`;
            group.style.transform = `translate(0px, 0px) scale(0.55) rotate(${dx < 0 ? 14 : -14}deg)`;
            group.style.opacity = '0.95';

            requestAnimationFrame(() => {
                requestAnimationFrame(() => {
                    group.style.transform = `translate(${dx}px, ${dy}px) scale(1.04) rotate(0deg)`;
                });
            });

            setTimeout(() => {
                group.remove();
                resolve();
            }, durationMs + 30);
        });
    }

    function triggerComicBurst(act) {
        const fxLayer = document.getElementById('fx-layer');
        const shakeTarget = isMobileCompactMode()
            ? document.getElementById('desktop-stage')
            : document.getElementById('casino-arena');
        if (shakeTarget) {
            shakeTarget.classList.remove('screen-shake');
            void shakeTarget.offsetWidth;
            shakeTarget.classList.add('screen-shake');
        }

        let label = `💥 ${act.nickname}：${act.hand_label}！！`;
        if (act.hand_type === 'straight_flush') label = `⚡ SUPER!! 同花順轟炸！！`;
        else if (act.hand_type === 'four_of_a_kind') label = `💣 KAPOW!! 鐵支炸彈！！`;
        else if (act.hand_type === 'dragon') label = `🐉 神蹟降臨！！十三張一條龍！！`;
        else if (act.has_spade_two) label = `👑 BOSS!! 黑桃大老二鎮場！！`;
        else label = `🔥 老二壓境！！`;

        const burst = document.createElement('div');
        burst.className = 'comic-burst';
        burst.innerText = label;
        fxLayer.appendChild(burst);
        setTimeout(() => burst.remove(), 1100);
    }

    function showSpeechBubble(playerId, text, duration = 2800) {
        activeBubbles[playerId] = { text, expiresAt: Date.now() + duration };
        const bubble = document.getElementById(`bubble-${playerId}`);
        if (bubble) {
            bubble.innerText = text;
            bubble.classList.add('visible');
        }
        clearTimeout(bubbleTimers[playerId]);
        bubbleTimers[playerId] = setTimeout(() => {
            delete activeBubbles[playerId];
            const b = document.getElementById(`bubble-${playerId}`);
            if (b) b.classList.remove('visible');
        }, duration);

        // 手機版同步顯示於桌面舞台頂端動態台詞條（不遮牌、不推擠版面）
        const strip = document.getElementById('mobile-speech-strip');
        if (strip) {
            const p = (latestServerState && latestServerState.players || []).find(x => x.id === playerId);
            const avatarSvg = getHeroSvg(p ? p.avatar : 'superman');
            const speaker = p ? p.nickname : '英雄';
            strip.innerHTML = `<span class="mobile-speech-avatar">${avatarSvg}</span><span class="mobile-speech-text">${escapeHtml(speaker)}：${escapeHtml(text)}</span>`;
            strip.classList.add('visible');
            clearTimeout(mobileSpeechTimer);
            mobileSpeechTimer = setTimeout(() => {
                strip.classList.remove('visible');
            }, duration);
        }
    }

    // ==========================================
    // 5. 四方英雄席位、手機精簡對手列、桌面與手牌智慧渲染
    // ==========================================
    function renderSeats(state, highlightActorId = null, forcePassId = null) {
        const players = state.players || [];
        if (players.length === 0) return;

        let myIdx = players.findIndex(p => p.id === currentPlayerId);
        if (myIdx < 0) myIdx = 0;

        // 依相對座位擺放：下=自己, 左=+1, 上=+2, 右=+3
        const seatMapping = [
            { slotId: 'seat-bottom', dirLabel: '⬇️ 本尊', shortDir: '本尊', offset: 0 },
            { slotId: 'seat-left',   dirLabel: '⬅️ 左家', shortDir: '左家', offset: 1 },
            { slotId: 'seat-top',    dirLabel: '⬆️ 對家', shortDir: '對家', offset: 2 },
            { slotId: 'seat-right',  dirLabel: '➡️ 右家', shortDir: '右家', offset: 3 },
        ];

        // 清除舊位置
        seatMapping.forEach(m => {
            document.getElementById(m.slotId).innerHTML = '';
        });

        const byRel = {};
        players.forEach((p, idx) => {
            const rel = (idx - myIdx + 4) % 4;
            byRel[rel] = p;
            const mapInfo = seatMapping[rel] || seatMapping[0];
            const slotEl = document.getElementById(mapInfo.slotId);

            const isActing = highlightActorId ? (p.id === highlightActorId) : p.is_current;
            const showPass = (forcePassId === p.id) || (!highlightActorId && p.last_action === 'pass');
            const isDanger = state.status === 'playing' && p.hand_count > 0 && p.hand_count <= 2;

            // 從 activeBubbles 狀態保留尚未到期的漫畫對話氣泡（不受 DOM 重繪影響）
            const bState = activeBubbles[p.id];
            const keepBubbleText = (bState && bState.expiresAt > Date.now()) ? bState.text : '';

            slotEl.innerHTML = `
                <div id="seat-card-${p.id}" data-dirlabel="${mapInfo.dirLabel}" class="hero-seat-card ${isActing ? 'current-turn' : ''}">
                    <div id="bubble-${p.id}" class="speech-bubble ${keepBubbleText ? 'visible' : ''}">${escapeHtml(keepBubbleText)}</div>
                    ${showPass ? '<div class="pass-stamp">PASS 💨</div>' : ''}
                    <div class="hero-avatar-wrap">${getHeroSvg(p.avatar)}</div>
                    <div class="hero-seat-meta">
                        <div class="hero-seat-dir">${mapInfo.dirLabel} · 積分 ${p.score >= 0 ? '+' + p.score : p.score} (${p.wins}勝)</div>
                        <div class="hero-seat-name">${escapeHtml(p.nickname)}</div>
                        <div class="hero-seat-sub">${escapeHtml(p.hero_title || '')}</div>
                        <div class="hero-card-counter ${isDanger ? 'danger-siren' : ''}">
                            ${state.status === 'waiting' ? '⏳ 等待開局' : (isDanger ? `🚨 剩 ${p.hand_count} 張拉警報!` : `🂠 手牌 ${p.hand_count} 張`)}
                        </div>
                    </div>
                </div>
            `;
        });

        // 手機版：渲染 3 位對手極簡膠囊（只顯示打牌必知的名稱、剩餘張數、輪到誰、PASS、拉警報）
        const oppBar = document.getElementById('mobile-opponents-bar');
        if (oppBar) {
            oppBar.innerHTML = [1, 2, 3].map(rel => {
                const p = byRel[rel];
                const mapInfo = seatMapping[rel];
                if (!p) {
                    return `<div class="mobile-opp-pill empty-slot" onclick="openOpponentsModal()"><span>${mapInfo.shortDir} 空位</span></div>`;
                }
                const isActing = highlightActorId ? (p.id === highlightActorId) : p.is_current;
                const showPass = (forcePassId === p.id) || (!highlightActorId && p.last_action === 'pass');
                const isDanger = state.status === 'playing' && p.hand_count > 0 && p.hand_count <= 2;
                const countLabel = state.status === 'waiting'
                    ? '⏳'
                    : (isDanger ? `🚨${p.hand_count}` : `${p.hand_count}`);

                return `
                    <div id="mobile-opp-${p.id}" class="mobile-opp-pill ${isActing ? 'current-turn' : ''} ${showPass ? 'passed' : ''}" onclick="openOpponentsModal()" title="點擊查看完整戰績">
                        ${showPass ? '<span class="mobile-opp-pass-badge">PASS</span>' : ''}
                        <div class="mobile-opp-avatar">${getHeroSvg(p.avatar)}</div>
                        <div class="mobile-opp-info">
                            <div class="mobile-opp-name">${escapeHtml(p.nickname)}</div>
                            <div class="mobile-opp-sub">${isActing ? '⚡出牌中' : mapInfo.shortDir}</div>
                        </div>
                        <div class="mobile-opp-count ${isDanger ? 'danger-siren' : ''}">${countLabel}</div>
                    </div>
                `;
            }).join('');
        }

        // 手機版：渲染本尊整合精簡狀態條（頭像、暱稱、剩餘張數、積分/勝場＋選牌精簡預覽）
        const myStatusEl = document.getElementById('mobile-my-status');
        const me = byRel[0];
        if (myStatusEl && me) {
            const isMyTurn = highlightActorId ? (me.id === highlightActorId) : me.is_current;
            const isDanger = state.status === 'playing' && me.hand_count > 0 && me.hand_count <= 2;
            const scoreStr = me.score >= 0 ? `+${me.score}` : `${me.score}`;
            myStatusEl.className = `mobile-my-status ${isMyTurn ? 'my-turn' : ''}`;
            myStatusEl.innerHTML = `
                <div class="mobile-my-left">
                    <div class="mobile-my-avatar">${getHeroSvg(me.avatar)}</div>
                    <div class="mobile-my-name">${escapeHtml(me.nickname)}</div>
                </div>
                <div class="mobile-my-metrics">
                    <span id="mobile-inline-combo" class="mobile-inline-combo"></span>
                    <span class="mobile-my-cards-pill ${isDanger ? 'danger-siren' : ''}">
                        ${state.status === 'waiting' ? '⏳ 等待中' : (isDanger ? `🚨 剩 ${me.hand_count} 張` : `🂠 ${me.hand_count} 張`)}
                    </span>
                    <span class="mobile-my-score">分 ${scoreStr} · ${me.wins}勝</span>
                </div>
            `;
            updateComboPreview();
        }
    }

    function renderDesktopActionSnapshot(act) {
        const banner = document.getElementById('owner-banner');
        const tableArea = document.getElementById('table-cards');
        const dirLabel = getSeatDirectionLabel(act.player_id);

        banner.innerHTML = `
            <div class="owner-mini-avatar">${getHeroSvg(act.avatar)}</div>
            <span>${dirLabel ? dirLabel + ' · ' : ''}${escapeHtml(act.nickname)} 打出</span>
            <span class="hand-type-chip">${escapeHtml(act.hand_label)}</span>
        `;
        tableArea.innerHTML = (act.cards || []).map(c => renderCardHtml(c, false, '')).join('');
        tableArea.classList.remove('impact-pop');
        void tableArea.offsetWidth;
        tableArea.classList.add('impact-pop');
    }

    function renderDesktopCleared(act) {
        const banner = document.getElementById('owner-banner');
        const tableArea = document.getElementById('table-cards');
        banner.innerHTML = `
            <div class="owner-mini-avatar">${getHeroSvg(act.avatar)}</div>
            <span>✨ 三家過牌！由【${escapeHtml(act.nickname)}】自由出牌</span>
        `;
        tableArea.innerHTML = `<span style="color: rgba(253,224,71,0.75); font-weight:800;">✨ 桌面已清空 · 自由領出新牌型</span>`;
    }

    function renderDesktopFinal(state) {
        const banner = document.getElementById('owner-banner');
        const tableArea = document.getElementById('table-cards');

        if (state.table_cards && state.table_cards.length > 0) {
            const owner = (state.players || []).find(p => p.id === state.table_player_id);
            const dirLabel = owner ? getSeatDirectionLabel(owner.id) : '';
            banner.innerHTML = `
                ${owner ? `<div class="owner-mini-avatar">${getHeroSvg(owner.avatar)}</div>` : ''}
                <span>${dirLabel ? dirLabel + ' · ' : ''}${escapeHtml(owner ? owner.nickname : '英雄')} 打出</span>
                <span class="hand-type-chip">${escapeHtml(state.table_hand_label || '牌組')}</span>
            `;
            tableArea.innerHTML = state.table_cards.map(c => renderCardHtml(c, false, '')).join('');
        } else if (state.status === 'finished' && state.winner) {
            banner.innerHTML = `<span>🏆 本局冠軍：${escapeHtml(state.winner)}！</span>`;
            tableArea.innerHTML = `<span style="color:#fde047; font-weight:900; font-size:1.05rem;">🎉 點選「再來一局」繼續累積英雄積分！</span>`;
        } else {
            const curr = (state.players || [])[state.current_turn_index];
            banner.innerHTML = `<span>🃏 自由出牌桌面 ${curr ? `（等待 ${escapeHtml(curr.nickname)} 領出）` : ''}</span>`;
            tableArea.innerHTML = `<span style="color: rgba(255,255,255,0.55); font-weight:700;">${state.is_first_turn ? '💡 開局首手必須包含梅花 3 (♣3)' : '目前桌面無牌，可任出合法牌型'}</span>`;
        }
    }

    function syncHandFromState(state) {
        if (!Array.isArray(state.my_hand)) return;
        const incomingSet = new Set(state.my_hand);
        // 清除已不在手上的舊選牌，防止卡手錯誤
        for (const c of Array.from(selectedCards)) {
            if (!incomingSet.has(c)) selectedCards.delete(c);
        }

        const sig = [...state.my_hand].sort().join(',');
        // 關鍵穩定性修正：只有手牌真正變動時才重建 DOM，輪詢絕不打斷滑鼠點擊與自訂排序！
        if (sig !== lastHandSignature) {
            lastHandSignature = sig;
            cachedHand = [...state.my_hand];
            sortCachedHand();
            renderHandDOM();
            updateComboPreview();
        }
    }

    function renderHandDOM() {
        const handArea = document.getElementById('my-hand-area');
        if (cachedHand.length === 0) {
            handArea.innerHTML = `<span style="color:rgba(255,255,255,0.45); align-self:center;">目前無手牌</span>`;
            return;
        }
        handArea.innerHTML = cachedHand.map(c => renderCardHtml(c, selectedCards.has(c), `toggleCard('${c}')`)).join('');
    }

    function syncHandSelectionDOM() {
        document.querySelectorAll('#my-hand-area .card').forEach(el => {
            const c = el.dataset.card;
            el.classList.toggle('selected', selectedCards.has(c));
        });
    }

    function toggleCard(card) {
        if (selectedCards.has(card)) {
            selectedCards.delete(card);
        } else {
            selectedCards.add(card);
        }
        playSfx('select');
        syncHandSelectionDOM();
        updateComboPreview();
    }

    // 前端即時牌型預覽器
    function classifyClientPreview(cards) {
        const n = cards.length;
        if (n === 0) return { ok: null, text: '點擊撲克牌選取組合（或按「💡 提示出牌」）' };
        const parsed = cards.map(c => ({ r: c.slice(0, -1), s: c.slice(-1) }));
        const counts = {};
        parsed.forEach(p => counts[p.r] = (counts[p.r] || 0) + 1);
        const uniqueRanks = Object.keys(counts);

        if (n === 1) return { ok: true, text: `✅ 已選：單張 (${cards[0]})` };
        if (n === 2) {
            if (uniqueRanks.length === 1) return { ok: true, text: `✅ 已選：對子 (${uniqueRanks[0]} 一對)` };
            return { ok: false, text: `⚠️ 2 張牌須同點數才構成「對子」` };
        }
        if (n === 3) return { ok: false, text: `💡 台灣大老二無單獨三條，再選 2 張對子可湊「葫蘆」！` };
        if (n === 4) return { ok: false, text: `💡 已選 4 張：若為鐵支請再配 1 張任意雜牌湊滿 5 張！` };
        if (n === 5) {
            const isFlush = new Set(parsed.map(p => p.s)).size === 1;
            const rSet = new Set(uniqueRanks);
            let isStraight = false;
            if (rSet.size === 5) {
                const a2345 = ['A','2','3','4','5'].every(x => rSet.has(x));
                const s23456 = ['2','3','4','5','6'].every(x => rSet.has(x));
                const vals = uniqueRanks.map(r => RANK_VAL[r]).sort((a,b)=>a-b);
                const normalSt = !rSet.has('2') && (vals[4] - vals[0] === 4);
                isStraight = a2345 || s23456 || normalSt;
            }
            if (isStraight && isFlush) return { ok: true, text: `⚡ 已選：同花順（超級怪物牌！）` };
            const cv = Object.values(counts).sort((a,b)=>a-b);
            if (cv.length === 2 && cv[0] === 1 && cv[1] === 4) return { ok: true, text: `💣 已選：鐵支（可轟炸單張/對子/五張！）` };
            if (cv.length === 2 && cv[0] === 2 && cv[1] === 3) return { ok: true, text: `🔥 已選：葫蘆 (Full House)` };
            if (isStraight) return { ok: true, text: `✅ 已選：順子 (Straight)` };
            return { ok: false, text: `⚠️ 這 5 張不構成順子、葫蘆、鐵支或同花順` };
        }
        if (n === 13 && uniqueRanks.length === 13) return { ok: true, text: `🐉 傳說牌型：十三張一條龍！！` };
        return { ok: false, text: `⚠️ 已選 ${n} 張（合法張數為 1、2 或 5 張）` };
    }

    function updateComboPreview() {
        const badge = document.getElementById('combo-preview');
        const arr = Array.from(selectedCards);
        const info = classifyClientPreview(arr);
        badge.className = 'combo-preview-badge' + (info.ok === true ? ' valid' : info.ok === false ? ' invalid' : '');
        badge.innerText = info.text;

        const inline = document.getElementById('mobile-inline-combo');
        if (inline) {
            if (arr.length === 0) {
                inline.className = 'mobile-inline-combo';
                inline.innerText = '';
            } else {
                inline.className = 'mobile-inline-combo ' + (info.ok === true ? 'valid' : 'invalid');
                inline.innerText = info.text.replace(/^([✅🔥💣⚡🐉⚠️💡]\\s*)(已選：)?/, '$1');
            }
        }
    }

    function updateControlsAndLogs(state) {
        const gamePanel = document.getElementById('game-panel');
        if (gamePanel) gamePanel.dataset.status = state.status || 'waiting';

        const statusText = state.status === 'waiting' ? '等待開戰' : state.status === 'playing' ? `第 ${state.round_number} 局對戰中` : `第 ${state.round_number} 局已結束`;
        document.getElementById('room-info-text').innerText = `房號: ${state.room_id} ｜ ${statusText}`;

        const turnBanner = document.getElementById('turn-banner-text');
        const mobileTurnPill = document.getElementById('mobile-turn-pill');
        let turnMsg = '';
        let turnColor = '#86efac';
        let isMyTurnHighlight = false;

        if (state.status === 'playing') {
            if (state.is_my_turn) {
                turnColor = '#fde047';
                isMyTurnHighlight = true;
                turnMsg = state.is_free_lead
                    ? (state.is_first_turn ? '⚡ 輪到你開局！（請出含 ♣3 的牌型）' : '⚡ 輪到你自由出牌！')
                    : '⚡ 輪到你壓牌或過牌！';
            } else {
                const curr = (state.players || [])[state.current_turn_index];
                turnColor = '#93c5fd';
                turnMsg = `⏳ 等待 ${curr ? curr.nickname : '對手'} 出牌...`;
            }
        } else if (state.status === 'finished') {
            turnColor = '#fde047';
            turnMsg = `🏆 贏家：${state.winner || ''}`;
        } else {
            turnColor = '#86efac';
            turnMsg = state.is_host ? '請點選下方「開始遊戲」' : '等待房主開始遊戲...';
        }
        turnBanner.style.color = turnColor;
        turnBanner.innerText = turnMsg;
        if (mobileTurnPill) {
            mobileTurnPill.innerText = turnMsg;
            mobileTurnPill.classList.toggle('my-turn', isMyTurnHighlight);
        }

        const btnStart = document.getElementById('btn-start');
        const btnPlay = document.getElementById('btn-play');
        const btnPass = document.getElementById('btn-pass');
        const btnRematchMain = document.getElementById('btn-rematch-main');
        const btnRematchTop = document.getElementById('btn-rematch-top');

        if (state.status === 'waiting') {
            btnStart.style.display = state.is_host ? 'inline-flex' : 'none';
            btnPlay.style.display = 'none';
            btnPass.style.display = 'none';
            btnRematchMain.style.display = 'none';
            btnRematchTop.style.display = 'none';
        } else if (state.status === 'playing') {
            btnStart.style.display = 'none';
            btnPlay.style.display = 'inline-flex';
            btnPass.style.display = 'inline-flex';
            btnRematchMain.style.display = 'none';
            btnRematchTop.style.display = 'none';

            btnPlay.disabled = !state.is_my_turn;
            btnPass.disabled = !state.can_pass;
            btnPass.title = state.is_free_lead ? '您擁有自由出牌權，不可過牌' : '放棄本輪跟牌';
        } else {
            btnStart.style.display = 'none';
            btnPlay.style.display = 'none';
            btnPass.style.display = 'none';
            btnRematchMain.style.display = 'inline-flex';
            btnRematchTop.style.display = 'inline-flex';
        }

        // 日誌僅在內容變更時更新，保留玩家捲動位置
        const logBox = document.getElementById('log-box');
        const newLogHtml = (state.log || []).map(l => `<div>${escapeHtml(l)}</div>`).join('');
        if (logBox._lastHtml !== newLogHtml) {
            const wasAtBottom = (logBox.scrollHeight - logBox.scrollTop - logBox.clientHeight) < 30;
            logBox.innerHTML = newLogHtml;
            logBox._lastHtml = newLogHtml;
            if (wasAtBottom) logBox.scrollTop = logBox.scrollHeight;
        }

        const oppModal = document.getElementById('opponents-modal-backdrop');
        if (oppModal && oppModal.classList.contains('open')) {
            renderOpponentsModalContent(state);
        }
    }

    function checkRoundSummaryModal(state) {
        if (state.status !== 'finished' || !state.round_summary) return;
        const sum = state.round_summary;
        if (lastShownSummaryRound === sum.round_number) return;
        lastShownSummaryRound = sum.round_number;

        document.getElementById('summary-hero-avatar').innerHTML = getHeroSvg(sum.winner_avatar);
        document.getElementById('summary-title').innerText = `🏆 ${sum.winner_nickname} 奪得第 ${sum.round_number} 局勝利！`;
        document.getElementById('summary-subtitle').innerText = `本局狂贏 +${sum.total_gain} 積分（含台灣大老二雙倍/老二悶死加倍結算）`;

        const listEl = document.getElementById('summary-list');
        listEl.innerHTML = (sum.details || []).map(d => `
            <div class="summary-row ${d.is_winner ? 'winner-row' : ''}">
                <div style="display:flex; align-items:center; gap:10px;">
                    <div style="width:40px; height:40px; border-radius:50%; overflow:hidden; border:1.5px solid #fde047; flex-shrink:0;">
                        ${getHeroSvg(d.avatar)}
                    </div>
                    <div>
                        <div style="font-weight:900; font-size:0.95rem;">${escapeHtml(d.nickname)} <span style="font-size:0.78rem; color:#94a3b8;">(總分 ${d.total_score >= 0 ? '+' + d.total_score : d.total_score})</span></div>
                        <div style="font-size:0.76rem; color:#fbbf24;">${escapeHtml((d.reasons || []).join(' · '))}</div>
                    </div>
                </div>
                <div style="font-weight:900; font-size:1.05rem; color:${d.delta >= 0 ? '#4ade80' : '#f87171'};">
                    ${d.delta >= 0 ? '+' + d.delta : d.delta}
                </div>
            </div>
        `).join('');

        document.getElementById('summary-modal-backdrop').classList.add('open');
    }

    function closeSummaryModal() {
        document.getElementById('summary-modal-backdrop').classList.remove('open');
    }

    function renderOpponentsModalContent(state) {
        const listEl = document.getElementById('opponents-modal-list');
        if (!listEl || !state) return;
        const players = state.players || [];
        let myIdx = players.findIndex(p => p.id === currentPlayerId);
        if (myIdx < 0) myIdx = 0;
        const dirLabels = ['⬇️ 本尊', '⬅️ 左家', '⬆️ 對家', '➡️ 右家'];

        listEl.innerHTML = players.map((p, idx) => {
            const rel = (idx - myIdx + 4) % 4;
            const isDanger = state.status === 'playing' && p.hand_count > 0 && p.hand_count <= 2;
            const scoreStr = p.score >= 0 ? `+${p.score}` : `${p.score}`;
            const statusTag = p.is_current
                ? '⚡ 出牌中'
                : (p.last_action === 'pass' ? '💨 PASS' : (state.status === 'waiting' ? '⏳ 等待中' : '待機'));
            return `
                <div class="summary-row ${p.is_current ? 'winner-row' : ''}">
                    <div style="display:flex; align-items:center; gap:9px; min-width:0;">
                        <div style="width:36px; height:36px; border-radius:50%; overflow:hidden; border:1.5px solid #fde047; flex-shrink:0;">
                            ${getHeroSvg(p.avatar)}
                        </div>
                        <div style="min-width:0;">
                            <div style="font-weight:900; font-size:0.88rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                                ${dirLabels[rel]} · ${escapeHtml(p.nickname)}
                            </div>
                            <div style="font-size:0.74rem; color:#fbbf24;">${escapeHtml(p.hero_title || '')} · 積分 ${scoreStr} (${p.wins}勝)</div>
                        </div>
                    </div>
                    <div style="text-align:right; flex-shrink:0;">
                        <div style="font-weight:900; font-size:0.86rem; color:${isDanger ? '#f87171' : '#fde047'};">
                            ${state.status === 'waiting' ? '⏳' : (isDanger ? `🚨 剩 ${p.hand_count} 張` : `🂠 ${p.hand_count} 張`)}
                        </div>
                        <div style="font-size:0.7rem; color:#94a3b8;">${statusTag}</div>
                    </div>
                </div>
            `;
        }).join('');
    }

    function openOpponentsModal() {
        if (!latestServerState) return;
        renderOpponentsModalContent(latestServerState);
        document.getElementById('opponents-modal-backdrop').classList.add('open');
    }

    function closeOpponentsModal() {
        const el = document.getElementById('opponents-modal-backdrop');
        if (el) el.classList.remove('open');
    }

    function renderCardHtml(cardStr, isSelected = false, onclickAttr = '') {
        const rank = cardStr.slice(0, -1);
        const suitChar = cardStr.slice(-1);
        const isRed = (suitChar === 'H' || suitChar === 'D');
        const isBossTwo = (rank === '2');
        const suitSymbols = { 'C': '♣', 'D': '♦', 'H': '♥', 'S': '♠' };
        const symbol = suitSymbols[suitChar] || suitChar;

        let centerIcon = symbol;
        if (cardStr === '2S') centerIcon = '👑';
        else if (rank === '2') centerIcon = '🔥';
        else if (rank === 'A') centerIcon = symbol;
        else if (rank === 'K') centerIcon = '♔';
        else if (rank === 'Q') centerIcon = '♕';
        else if (rank === 'J') centerIcon = '⚔';

        return `<div class="card ${isRed ? 'red' : ''} ${isBossTwo ? 'boss-two' : ''} ${isSelected ? 'selected' : ''}" data-card="${cardStr}" ${onclickAttr ? `onclick="${onclickAttr}"` : ''}>
            ${cardStr === '2S' ? '<span class="card-boss-tag">大老二</span>' : ''}
            <div class="card-corner"><span>${rank}</span><span>${symbol}</span></div>
            <div class="card-center-art">${centerIcon}</div>
            <div class="card-corner bottom"><span>${rank}</span><span>${symbol}</span></div>
        </div>`;
    }

    function copyRoomLink() {
        if (!currentRoomId) return;
        if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(currentRoomId)
                .then(() => showToast(`📋 房號 ${currentRoomId} 已複製！`, '#15803d'))
                .catch(() => fallbackCopy(currentRoomId));
        } else {
            fallbackCopy(currentRoomId);
        }
    }

    function fallbackCopy(text) {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        try {
            document.execCommand('copy');
            showToast(`📋 房號 ${text} 已複製！`, '#15803d');
        } catch (e) {
            showToast(`房號：${text}`, '#2563eb');
        }
        ta.remove();
    }

    function escapeHtml(str) {
        return String(str || '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    window.onload = () => {
        initHeroPicker();
        if (currentRoomId && currentPlayerId) {
            enterGameUI();
            pollState(true);
        }
    };
</script>
</body>
</html>
"""


# ==========================================
# 5. HTTP 伺服器與 REST API 路由
# ==========================================

class BigTwoHTTPRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        query = parse_qs(parsed_url.query)

        if path == '/':
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(EMBEDDED_HTML.encode('utf-8'))
        elif path.startswith('/assets/icons/'):
            filename = path[len('/assets/icons/'):]
            if not re.fullmatch(r'[a-z0-9_]+\.webp', filename):
                self.send_error(404, "Not Found")
                return
            icon_path = ASSETS_ICONS_DIR / filename
            if not icon_path.is_file():
                self.send_error(404, "Not Found")
                return
            data = icon_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/webp")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(data)
        elif path == '/favicon.ico':
            icon_path = ASSETS_ICONS_DIR / "superman.webp"
            if icon_path.is_file():
                data = icon_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/webp")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_response(204)
                self.end_headers()
        elif path == '/health':
            self._send_json(200, {"status": "ok"})
        elif path == '/api/room/state':
            room_id = query.get('room_id', [''])[0]
            player_id = query.get('player_id', [''])[0]
            try:
                state = get_room_state(room_id, player_id)
                self._send_json(200, state)
            except ValueError as e:
                self._send_json(400, {"error": str(e)})
        elif path == '/api/room/hint':
            room_id = query.get('room_id', [''])[0]
            player_id = query.get('player_id', [''])[0]
            try:
                idx = int(query.get('idx', ['0'])[0])
            except ValueError:
                idx = 0
            try:
                hint = get_hint(room_id, player_id, idx)
                self._send_json(200, hint)
            except ValueError as e:
                self._send_json(400, {"error": str(e)})
        else:
            self.send_error(404, "Not Found")

    def do_POST(self):
        parsed_url = urlparse(self.path)
        path = parsed_url.path

        content_length = int(self.headers.get('Content-Length', 0))
        body = {}
        if content_length > 0:
            try:
                body = json.loads(self.rfile.read(content_length).decode('utf-8'))
            except Exception:
                self._send_json(400, {"error": "無效的 JSON 格式"})
                return

        try:
            if path == '/api/single/start':
                nickname = body.get('nickname', '玩家')
                avatar = body.get('avatar', 'superman')
                result = create_single_player_game(nickname, avatar)
                self._send_json(200, result)
            elif path == '/api/room/join':
                room_id = body.get('room_id', '')
                nickname = body.get('nickname', '玩家')
                avatar = body.get('avatar', 'superman')
                result = join_or_create_room(room_id, nickname, avatar)
                self._send_json(200, result)
            elif path == '/api/room/start':
                room_id = body.get('room_id', '')
                player_id = body.get('player_id', '')
                result = start_room_game(room_id, player_id)
                self._send_json(200, result)
            elif path == '/api/room/restart':
                room_id = body.get('room_id', '')
                player_id = body.get('player_id', '')
                result = restart_room_game(room_id, player_id)
                self._send_json(200, result)
            elif path == '/api/room/play':
                room_id = body.get('room_id', '')
                player_id = body.get('player_id', '')
                cards = body.get('cards', [])
                result = play_cards(room_id, player_id, cards)
                self._send_json(200, result)
            elif path == '/api/room/pass':
                room_id = body.get('room_id', '')
                player_id = body.get('player_id', '')
                result = pass_turn(room_id, player_id)
                self._send_json(200, result)
            elif path == '/api/room/taunt':
                room_id = body.get('room_id', '')
                player_id = body.get('player_id', '')
                taunt_id = body.get('taunt_id', 'bring_it')
                result = send_taunt(room_id, player_id, taunt_id)
                self._send_json(200, result)
            else:
                self.send_error(404, "Not Found")
        except ValueError as e:
            self._send_json(400, {"error": str(e)})
        except Exception as e:
            self._send_json(500, {"error": f"伺服器內部錯誤: {str(e)}"})

    def _send_json(self, status: int, data: dict):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def log_message(self, format, *args):
        pass


def create_server(host="127.0.0.1", port=8768, manager=None) -> ThreadingHTTPServer:
    global global_manager
    if manager is not None:
        global_manager = manager
    server = ThreadingHTTPServer((host, port), BigTwoHTTPRequestHandler)
    return server


# ==========================================
# 6. 主程式執行入口
# ==========================================
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="台灣大老二：超級英雄爆笑對戰伺服器")
    parser.add_argument('--host', default='127.0.0.1', help='綁定 IP 位址')
    parser.add_argument('--port', type=int, default=8768, help='監聽連接埠')
    args = parser.parse_args()

    server = create_server(host=args.host, port=args.port)
    print("==================================================")
    print(" 台灣大老二：超級英雄爆笑對戰伺服器已啟動！")
    print(f" 網頁前端請訪問: http://{args.host}:{args.port}")
    print("==================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n伺服器正在關閉...")
        server.server_close()

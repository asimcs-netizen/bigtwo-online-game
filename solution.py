import argparse
import json
import random
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# ==========================================
# 1. 撲克牌規則引擎模組 (Rules Engine)
# ==========================================

# 牌面點數對應數值
RANK_MAP = {
    '3': 1, '4': 2, '5': 3, '6': 4, '7': 5, '8': 6, '9': 7, '10': 8,
    'J': 9, 'Q': 10, 'K': 11, 'A': 12, '2': 13
}

# 花色對應數值 (梅花 < 方塊 < 紅心 < 黑桃)
SUIT_MAP = {
    'C': 1, 'D': 2, 'H': 3, 'S': 4
}

def card_value(card: str) -> tuple[int, int]:
    """計算單張牌的權重 (rank_val, suit_val)"""
    card = card.strip().upper()
    if len(card) == 3:
        rank = card[:2]
        suit = card[2]
    else:
        rank = card[0]
        suit = card[1]
    return (RANK_MAP.get(rank, 0), SUIT_MAP.get(suit, 0))

def _parse_card(card: str):
    card = card.strip().upper()
    if len(card) == 3:
        return card[:2], card[2]
    return card[0], card[1]

def classify_hand(cards: list[str]) -> tuple[str, tuple]:
    """
    辨識牌型並回傳 (hand_type, sort_key)。
    支援：single, pair, straight, full_house, four_of_a_kind, straight_flush
    """
    if not cards:
        return ("", ())

    n = len(cards)
    parsed = [_parse_card(c) for c in cards]
    # 依點數排序
    sorted_cards = sorted(cards, key=lambda c: (RANK_MAP[_parse_card(c)[0]], SUIT_MAP[_parse_card(c)[1]]))
    
    ranks = [p[0] for p in parsed]
    suits = [p[1] for p in parsed]
    rank_vals = [RANK_MAP[r] for r in ranks]
    
    rank_counts = {}
    for r in ranks:
        rank_counts[r] = rank_counts.get(r, 0) + 1

    # 1. 單張
    if n == 1:
        return ("single", (card_value(cards[0]),))

    # 2. 對子
    if n == 2:
        if len(rank_counts) == 1:
            # 兩張同點數
            max_c = max(cards, key=card_value)
            return ("pair", (card_value(max_c),))
        return ("", ())

    # 3. 五張牌型檢查
    if n == 5:
        is_flush = (len(set(suits)) == 1)
        
        # 檢查順子
        sv = sorted(rank_vals)
        is_straight = False
        if len(set(sv)) == 5 and (sv[-1] - sv[0] == 4):
            is_straight = True
        if len(set(sv)) == 5:
            if sv == list(range(sv[0], sv[0] + 5)):
                is_straight = True

        # 同花順
        if is_straight and is_flush:
            max_c = max(cards, key=card_value)
            return ("straight_flush", (card_value(max_c),))

        # 鐵支 (4+1)
        if len(rank_counts) == 2:
            counts_val = sorted(rank_counts.values())
            if counts_val == [1, 4]:
                quad_rank = [r for r, c in rank_counts.items() if c == 4][0]
                quad_cards = [c for c in cards if _parse_card(c)[0] == quad_rank]
                max_quad = max(quad_cards, key=card_value)
                return ("four_of_a_kind", (card_value(max_quad),))

            # 葫蘆 (3+2)
            if counts_val == [2, 3]:
                trip_rank = [r for r, c in rank_counts.items() if c == 3][0]
                trip_cards = [c for c in cards if _parse_card(c)[0] == trip_rank]
                max_trip = max(trip_cards, key=card_value)
                return ("full_house", (card_value(max_trip),))

        # 順子
        if is_straight:
            max_c = max(cards, key=card_value)
            return ("straight", (card_value(max_c),))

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

    # 牌型張數不同時，僅允許鐵支或同花順壓過單張／對子
    if len(play_cards) != len(table_cards):
        if p_type in ("four_of_a_kind", "straight_flush") and t_type in ("single", "pair"):
            return True
        return False

    # 階級比較
    hierarchy = {
        "single": 1,
        "pair": 2,
        "straight": 3,
        "full_house": 4,
        "four_of_a_kind": 5,
        "straight_flush": 6
    }

    p_rank_h = hierarchy.get(p_type, 0)
    t_rank_h = hierarchy.get(t_type, 0)

    if p_rank_h > t_rank_h:
        return True
    elif p_rank_h < t_rank_h:
        return False
    else:
        # 同牌型比大小
        return p_key > t_key


# ==========================================
# 2. 房間與對戰管理器 (BigTwoRoomManager)
# ==========================================

class BigTwoRoomManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.rooms = {}  # room_id -> room_state

    def create_single_game(self, nickname: str = "玩家") -> dict:
        with self.lock:
            room_id = "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=4))
            player_id = str(uuid.uuid4())
            
            ai_names = ["AI_阿發", "AI_志明", "AI_春嬌"]
            players = [
                {"id": player_id, "nickname": nickname, "is_ai": False, "hand_count": 13},
                {"id": f"ai_{uuid.uuid4().hex[:4]}", "nickname": ai_names[0], "is_ai": True, "hand_count": 13},
                {"id": f"ai_{uuid.uuid4().hex[:4]}", "nickname": ai_names[1], "is_ai": True, "hand_count": 13},
                {"id": f"ai_{uuid.uuid4().hex[:4]}", "nickname": ai_names[2], "is_ai": True, "hand_count": 13},
            ]
            
            room = {
                "room_id": room_id,
                "status": "waiting",
                "host_id": player_id,
                "players": players,
                "hands": {p["id"]: [] for p in players},
                "current_turn_index": 0,
                "table_cards": [],
                "table_player_id": None,
                "pass_streak": 0,
                "winner": None,
                "log": [f"{nickname} 建立了單人遊戲房間 {room_id}"]
            }
            self.rooms[room_id] = room
            self._start_game_internal(room_id, player_id)
            return {"room_id": room_id, "player_id": player_id, "status": "playing"}

    def join_or_create_room(self, room_id: str, nickname: str) -> dict:
        with self.lock:
            room_id = room_id.upper().strip()
            player_id = str(uuid.uuid4())
            if not room_id:
                room_id = "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=4))
            
            if room_id not in self.rooms:
                players = [{"id": player_id, "nickname": nickname, "is_ai": False, "hand_count": 13}]
                room = {
                    "room_id": room_id,
                    "status": "waiting",
                    "host_id": player_id,
                    "players": players,
                    "hands": {player_id: []},
                    "current_turn_index": 0,
                    "table_cards": [],
                    "table_player_id": None,
                    "pass_streak": 0,
                    "winner": None,
                    "log": [f"{nickname} 建立了房間 {room_id}"]
                }
                self.rooms[room_id] = room
            else:
                room = self.rooms[room_id]
                if room["status"] != "waiting":
                    raise ValueError("遊戲已經開始，無法加入")
                if len(room["players"]) >= 4:
                    raise ValueError("房間已滿 (最多4人)")
                
                room["players"].append({"id": player_id, "nickname": nickname, "is_ai": False, "hand_count": 13})
                room["hands"][player_id] = []
                room["log"].append(f"{nickname} 加入了房間")

            return {"room_id": room_id, "player_id": player_id}

    def start_room_game(self, room_id: str, player_id: str) -> dict:
        with self.lock:
            room = self._get_room(room_id)
            if room["host_id"] != player_id:
                raise ValueError("只有房主可以開始遊戲")
            if room["status"] != "waiting":
                raise ValueError("遊戲已經開始或結束")
            
            self._start_game_internal(room_id, player_id)
            return self._get_state_dict(room, player_id)

    def _start_game_internal(self, room_id: str, host_id: str):
        room = self.rooms[room_id]
        ai_names = ["AI_阿發", "AI_志明", "AI_春嬌"]
        while len(room["players"]) < 4:
            ai_id = f"ai_{uuid.uuid4().hex[:4]}"
            ai_name = ai_names.pop(0) if ai_names else f"AI_{len(room['players'])+1}"
            room["players"].append({"id": ai_id, "nickname": ai_name, "is_ai": True, "hand_count": 13})
            room["hands"][ai_id] = []

        suits = ['C', 'D', 'H', 'S']
        ranks = ['3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A', '2']
        deck = [r + s for r in ranks for s in suits]
        random.shuffle(deck)

        for i, p in enumerate(room["players"]):
            p_hand = sorted(deck[i*13:(i+1)*13], key=card_value)
            room["hands"][p["id"]] = p_hand
            p["hand_count"] = len(p_hand)

        start_idx = 0
        for i, p in enumerate(room["players"]):
            if "3C" in room["hands"][p["id"]]:
                start_idx = i
                break

        room["current_turn_index"] = start_idx
        room["status"] = "playing"
        room["table_cards"] = []
        room["table_player_id"] = None
        room["pass_streak"] = 0
        room["winner"] = None
        room["log"].append("遊戲開始！手牌已發放。")
        
        self._process_ai_turns(room)

    def play_cards(self, room_id: str, player_id: str, cards: list[str]) -> dict:
        with self.lock:
            room = self._get_room(room_id)
            if room["status"] != "playing":
                raise ValueError("遊戲未進行中")
            
            current_player = room["players"][room["current_turn_index"]]
            if current_player["id"] != player_id:
                raise ValueError("還沒輪到您的回合")

            if not cards:
                raise ValueError("必須選擇要出的牌")

            player_hand = room["hands"][player_id]
            for c in cards:
                if c not in player_hand:
                    raise ValueError(f"您沒有牌: {c}")

            is_first_turn = (room["table_player_id"] is None and all(len(h) == 13 for h in room["hands"].values()))
            if is_first_turn and "3C" not in cards:
                raise ValueError("第一局第一手牌必須包含梅花3 (3C)")

            p_type, _ = classify_hand(cards)
            if not p_type:
                raise ValueError("不合法的牌型")

            if room["table_cards"] and room["table_player_id"] != player_id:
                if not can_beat(cards, room["table_cards"]):
                    raise ValueError("牌型不符或無法壓過桌面上的牌")

            for c in cards:
                player_hand.remove(c)
            current_player["hand_count"] = len(player_hand)
            
            room["table_cards"] = cards
            room["table_player_id"] = player_id
            room["pass_streak"] = 0
            room["log"].append(f"{current_player['nickname']} 打出了 {', '.join(cards)} ({p_type})")

            if len(player_hand) == 0:
                room["status"] = "finished"
                room["winner"] = current_player["nickname"]
                room["log"].append(f"🎉 遊戲結束！獲勝者是：{current_player['nickname']}")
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
                raise ValueError("您是牌局控制者，無法過牌")

            room["pass_streak"] += 1
            room["log"].append(f"{current_player['nickname']} 選擇過牌 (Pass)")

            active_players_count = len(room["players"])
            if room["pass_streak"] >= active_players_count - 1:
                room["table_cards"] = []
                room["table_player_id"] = None
                room["pass_streak"] = 0
                room["log"].append("桌面清空，上一輪贏家重新掌握出牌權")
            else:
                self._next_turn(room)

            self._process_ai_turns(room)
            return self._get_state_dict(room, player_id)

    def get_room_state(self, room_id: str, player_id: str) -> dict:
        with self.lock:
            room = self._get_room(room_id)
            return self._get_state_dict(room, player_id)

    def _get_room(self, room_id: str) -> dict:
        room_id = room_id.upper().strip()
        if room_id not in self.rooms:
            raise ValueError(f"找不到房間: {room_id}")
        return self.rooms[room_id]

    def _next_turn(self, room: dict):
        room["current_turn_index"] = (room["current_turn_index"] + 1) % len(room["players"])

    def _process_ai_turns(self, room: dict):
        while room["status"] == "playing":
            current_player = room["players"][room["current_turn_index"]]
            if not current_player["is_ai"]:
                break

            ai_id = current_player["id"]
            ai_hand = room["hands"][ai_id]
            table_cards = room["table_cards"]
            table_pid = room["table_player_id"]

            is_first_turn = (table_pid is None and all(len(h) == 13 for h in room["hands"].values()))
            chosen_play = None

            if not table_cards or table_pid == ai_id:
                if is_first_turn and "3C" in ai_hand:
                    chosen_play = ["3C"]
                else:
                    chosen_play = [ai_hand[0]]
            else:
                n = len(table_cards)
                valid_plays = []
                
                if n == 1:
                    for c in ai_hand:
                        if can_beat([c], table_cards):
                            valid_plays.append([c])
                elif n == 2:
                    ranks = set(_parse_card(c)[0] for c in ai_hand)
                    for r in ranks:
                        pair = [c for c in ai_hand if _parse_card(c)[0] == r]
                        if len(pair) >= 2:
                            candidate = pair[:2]
                            if can_beat(candidate, table_cards):
                                valid_plays.append(candidate)

                if valid_plays:
                    chosen_play = valid_plays[0]

            if chosen_play:
                for c in chosen_play:
                    ai_hand.remove(c)
                current_player["hand_count"] = len(ai_hand)
                p_type, _ = classify_hand(chosen_play)

                room["table_cards"] = chosen_play
                room["table_player_id"] = ai_id
                room["pass_streak"] = 0
                room["log"].append(f"{current_player['nickname']} 打出了 {', '.join(chosen_play)} ({p_type})")

                if len(ai_hand) == 0:
                    room["status"] = "finished"
                    room["winner"] = current_player["nickname"]
                    room["log"].append(f"🎉 遊戲結束！獲勝者是：{current_player['nickname']}")
                    break

                self._next_turn(room)
            else:
                room["pass_streak"] += 1
                room["log"].append(f"{current_player['nickname']} 選擇過牌 (Pass)")
                active_players_count = len(room["players"])
                if room["pass_streak"] >= active_players_count - 1:
                    room["table_cards"] = []
                    room["table_player_id"] = None
                    room["pass_streak"] = 0
                    room["log"].append("桌面清空，上一輪贏家重新掌握出牌權")
                else:
                    self._next_turn(room)

    def _get_state_dict(self, room: dict, player_id: str) -> dict:
        my_hand = room["hands"].get(player_id, [])
        is_my_turn = False
        if room["status"] == "playing" and room["players"]:
            curr = room["players"][room["current_turn_index"]]
            is_my_turn = (curr["id"] == player_id)

        public_players = []
        for p in room["players"]:
            public_players.append({
                "id": p["id"],
                "nickname": p["nickname"],
                "is_ai": p["is_ai"],
                "hand_count": p["hand_count"],
                "is_current": (room["status"] == "playing" and room["players"][room["current_turn_index"]]["id"] == p["id"])
            })

        return {
            "room_id": room["room_id"],
            "status": room["status"],
            "host_id": room["host_id"],
            "is_host": (room["host_id"] == player_id),
            "players": public_players,
            "my_hand": my_hand,
            "current_turn_index": room["current_turn_index"],
            "is_my_turn": is_my_turn,
            "table_cards": room["table_cards"],
            "table_player_id": room["table_player_id"],
            "pass_streak": room["pass_streak"],
            "winner": room["winner"],
            "log": room["log"][-15:]
        }


# 全域 Manager 實例
global_manager = BigTwoRoomManager()


# ==========================================
# 3. 模組層級便利介面 (相容規格與測試用)
# ==========================================

def create_single_player_game(nickname: str = "玩家") -> dict:
    return global_manager.create_single_game(nickname)

def join_or_create_room(room_id: str, nickname: str) -> dict:
    return global_manager.join_or_create_room(room_id, nickname)

def start_room_game(room_id: str, player_id: str) -> dict:
    return global_manager.start_room_game(room_id, player_id)

def play_cards(room_id: str, player_id: str, cards: list[str]) -> dict:
    return global_manager.play_cards(room_id, player_id, cards)

def pass_turn(room_id: str, player_id: str) -> dict:
    return global_manager.pass_turn(room_id, player_id)

def get_room_state(room_id: str, player_id: str) -> dict:
    return global_manager.get_room_state(room_id, player_id)


# ==========================================
# 4. 介面與 API 規格 (HTTP Server & Handlers)
# ==========================================

EMBEDDED_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
    <meta charset="UTF-8">
    <title>台灣大老二 (Big Two) 賭桌</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
        body { background-color: #0b2e13; color: #fff; min-height: 100vh; display: flex; flex-direction: column; align-items: center; justify-content: flex-start; padding: 20px; }
        h1 { margin-bottom: 10px; font-size: 1.8rem; letter-spacing: 2px; color: #ffd700; text-shadow: 0 2px 4px rgba(0,0,0,0.5); }
        .card { width: 56px; height: 86px; background: #fff; color: #000; border-radius: 6px; display: inline-flex; flex-direction: column; justify-content: space-between; padding: 5px; font-weight: bold; font-size: 0.95rem; cursor: pointer; user-select: none; box-shadow: 0 4px 8px rgba(0,0,0,0.3); transition: transform 0.2s, background-color 0.2s; position: relative; }
        .card.red { color: #d32f2f; }
        .card.selected { transform: translateY(-15px); border: 2px solid #ffeb3b; background-color: #fffde7; }
        .card:hover { transform: translateY(-5px); }
        
        .container { width: 100%; max-width: 960px; display: flex; flex-direction: column; gap: 15px; }
        .card-panel, .lobby-panel { background: rgba(0, 0, 0, 0.4); border: 1px solid rgba(255,255,255,0.2); border-radius: 12px; padding: 20px; backdrop-filter: blur(5px); }
        
        .table-area { min-height: 140px; background: radial-gradient(circle, #134e24 0%, #0a2913 100%); border: 3px dashed rgba(255,215,0,0.4); border-radius: 10px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; padding: 15px; position: relative; }
        .table-cards { display: flex; gap: 8px; min-height: 90px; align-items: center; }
        
        .players-ring { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; text-align: center; }
        .player-box { background: rgba(0,0,0,0.3); padding: 10px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.1); font-size: 0.9rem; }
        .player-box.current { border-color: #ffd700; background: rgba(255,215,0,0.15); box-shadow: 0 0 10px rgba(255,215,0,0.5); }
        
        .my-hand-area { display: flex; flex-wrap: wrap; gap: 6px; min-height: 110px; align-items: center; justify-content: center; padding: 10px; background: rgba(0,0,0,0.2); border-radius: 8px; }
        
        .btn { background: #ffd700; color: #000; border: none; padding: 10px 20px; font-weight: bold; border-radius: 6px; cursor: pointer; transition: background 0.2s, transform 0.1s; }
        .btn:hover { background: #ffc107; transform: translateY(-2px); }
        .btn:active { transform: translateY(0); }
        .btn-danger { background: #d32f2f; color: #fff; }
        .btn-danger:hover { background: #c62828; }
        .btn-secondary { background: #607d8b; color: #fff; }
        
        .actions-bar { display: flex; gap: 15px; justify-content: center; align-items: center; margin-top: 10px; }
        
        .log-box { max-height: 100px; overflow-y: auto; background: rgba(0,0,0,0.6); font-family: monospace; font-size: 0.8rem; padding: 8px; border-radius: 4px; color: #a5d6a7; }
        
        .toast { position: fixed; top: 20px; right: 20px; background: #d32f2f; color: white; padding: 12px 24px; border-radius: 6px; box-shadow: 0 4px 12px rgba(0,0,0,0.3); z-index: 1000; opacity: 0; transition: opacity 0.3s; pointer-events: none; }
        .toast.show { opacity: 1; }
        
        input { padding: 10px; border-radius: 6px; border: 1px solid #ccc; font-size: 1rem; width: 200px; }
        .flex-row { display: flex; gap: 10px; justify-content: center; align-items: center; }
    </style>
</head>
<body>

    <div id="toast" class="toast">錯誤訊息</div>

    <h1>台灣大老二 (Big Two)</h1>

    <div class="container">
        <!-- 房間大廳 / 登入區 -->
        <div id="lobby-panel" class="lobby-panel">
            <h2 style="margin-bottom: 15px; font-size: 1.2rem; color: #a5d6a7;">加入或建立對戰</h2>
            <div class="flex-row" style="flex-wrap: wrap;">
                <input type="text" id="nickname-input" placeholder="請輸入玩家暱稱" value="賭神">
                <input type="text" id="room-input" placeholder="房間代碼 (留空開新房)" style="width: 210px;">
                <button class="btn" onclick="joinOrCreateRoom()">加入/建立房間</button>
                <button class="btn" style="background:#4caf50; color:#fff;" onclick="startSingleGame()">單人對戰 (AI補位)</button>
            </div>
        </div>

        <!-- 遊戲主賭桌 (預設隱藏) -->
        <div id="game-panel" class="card-panel" style="display: none;">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
                <span id="room-info-text" style="font-weight: bold; color: #ffd700;">房間: A1B2</span>
                <div>
                    <button class="btn btn-secondary" style="padding: 5px 10px; font-size: 0.8rem;" onclick="copyRoomLink()">複製房號</button>
                    <button class="btn btn-danger" style="padding: 5px 10px; font-size: 0.8rem;" onclick="leaveRoom()">離開房間</button>
                </div>
            </div>

            <!-- 玩家環形狀態 -->
            <div id="players-ring" class="players-ring" style="margin-bottom: 15px;">
                <!-- 動態產生 -->
            </div>

            <!-- 桌面牌區 -->
            <div class="table-area">
                <span id="table-status-label" style="font-size: 0.85rem; color: #a5d6a7;">桌面牌 (等待出牌)</span>
                <div id="table-cards" class="table-cards">
                    <span style="color: rgba(255,255,255,0.4); font-size: 0.9rem;">目前桌面無牌</span>
                </div>
            </div>

            <!-- 我的手牌 -->
            <div style="margin-top: 15px;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 5px;">
                    <span style="font-size: 0.9rem; color: #ffd700;">我的手牌 (點擊選取)</span>
                    <button class="btn btn-secondary" style="padding: 3px 8px; font-size: 0.75rem;" onclick="sortMyHand()">手牌排序</button>
                </div>
                <div id="my-hand-area" class="my-hand-area">
                    <!-- 動態手牌 -->
                </div>
            </div>

            <!-- 操作按鈕列 -->
            <div class="actions-bar">
                <button id="btn-start" class="btn" style="display:none; background:#4caf50; color:#fff;" onclick="startRoomGame()">開始遊戲 (AI補位)</button>
                <button id="btn-play" class="btn" onclick="playSelectedCards()">出牌</button>
                <button id="btn-pass" class="btn btn-danger" onclick="passTurn()">過牌 (Pass)</button>
            </div>

            <!-- 即時日誌 -->
            <div style="margin-top: 15px;">
                <div id="log-box" class="log-box">
                    [系統] 歡迎來到大老二遊戲，請建立或加入房間。
                </div>
            </div>
        </div>
    </div>

<script>
    let currentRoomId = sessionStorage.getItem('bigtwo_room_id') || null;
    let currentPlayerId = sessionStorage.getItem('bigtwo_player_id') || null;
    let selectedCards = new Set();
    let pollInterval = null;
    let cachedHand = [];

    function showToast(msg) {
        const t = document.getElementById('toast');
        t.innerText = msg;
        t.classList.add('show');
        setTimeout(() => t.classList.remove('show'), 3000);
    }

    async function apiPost(url, data) {
        try {
            const res = await fetch(url, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            const json = await res.json();
            if (!res.ok) throw new Error(json.error || '未知錯誤');
            return json;
        } catch (err) {
            showToast(err.message);
            throw err;
        }
    }

    async function startSingleGame() {
        const nickname = document.getElementById('nickname-input').value.trim() || '玩家';
        try {
            const res = await apiPost('/api/single/start', { nickname });
            setCredentials(res.room_id, res.player_id);
            enterGameUI();
            await pollState(); // 單人模式建立時即自動開局，直接同步狀態
        } catch (e) {}
    }

    async function joinOrCreateRoom() {
        const nickname = document.getElementById('nickname-input').value.trim() || '玩家';
        const roomId = document.getElementById('room-input').value.trim();
        try {
            const res = await apiPost('/api/room/join', { room_id: roomId, nickname });
            setCredentials(res.room_id, res.player_id);
            enterGameUI();
            pollState();
        } catch (e) {}
    }

    async function startRoomGame() {
        try {
            await apiPost('/api/room/start', { room_id: currentRoomId, player_id: currentPlayerId });
            pollState();
        } catch(e) {}
    }

    async function playSelectedCards() {
        if (selectedCards.size === 0) {
            showToast('請先選擇要出的牌');
            return;
        }
        try {
            await apiPost('/api/room/play', {
                room_id: currentRoomId,
                player_id: currentPlayerId,
                cards: Array.from(selectedCards)
            });
            selectedCards.clear();
            pollState();
        } catch(e) {}
    }

    async function passTurn() {
        try {
            await apiPost('/api/room/pass', {
                room_id: currentRoomId,
                player_id: currentPlayerId
            });
            selectedCards.clear();
            pollState();
        } catch(e) {}
    }

    function leaveRoom() {
        sessionStorage.removeItem('bigtwo_room_id');
        sessionStorage.removeItem('bigtwo_player_id');
        currentRoomId = null;
        currentPlayerId = null;
        if (pollInterval) {
            clearInterval(pollInterval);
            pollInterval = null;
        }
        document.getElementById('game-panel').style.display = 'none';
        document.getElementById('lobby-panel').style.display = 'block';
    }

    function setCredentials(roomId, playerId) {
        currentRoomId = roomId;
        currentPlayerId = playerId;
        sessionStorage.setItem('bigtwo_room_id', roomId);
        sessionStorage.setItem('bigtwo_player_id', playerId);
    }

    function enterGameUI() {
        document.getElementById('lobby-panel').style.display = 'none';
        document.getElementById('game-panel').style.display = 'block';
        if (!pollInterval) {
            pollInterval = setInterval(pollState, 1200);
        }
    }

    async function pollState() {
        if (!currentRoomId || !currentPlayerId) return;
        try {
            const res = await fetch(`/api/room/state?room_id=${currentRoomId}&player_id=${currentPlayerId}`);
            if (!res.ok) {
                if (res.status === 400) {
                    leaveRoom();
                    showToast('房間已失效或不存在');
                }
                return;
            }
            const state = await res.json();
            renderState(state);
        } catch(e) {}
    }

    function renderState(state) {
        document.getElementById('room-info-text').innerText = `房間: ${state.room_id} | 狀態: ${state.status === 'waiting' ? '等待開始' : state.status === 'playing' ? '對戰中' : '已結束'}`;
        
        const ring = document.getElementById('players-ring');
        ring.innerHTML = '';
        state.players.forEach(p => {
            const div = document.createElement('div');
            div.className = `player-box ${p.is_current ? 'current' : ''}`;
            div.innerHTML = `<strong>${p.nickname}</strong>${p.is_ai ? ' (AI)' : ''}<br>${state.status === 'waiting' ? '等待開局' : '剩餘手牌: <b>' + p.hand_count + '</b>'}`;
            ring.appendChild(div);
        });

        const tableArea = document.getElementById('table-cards');
        const tableLabel = document.getElementById('table-status-label');
        if (state.table_cards && state.table_cards.length > 0) {
            tableLabel.innerText = `桌面牌 (出牌者: ${state.players.find(p=>p.id===state.table_player_id)?.nickname || '未知'})`;
            tableArea.innerHTML = state.table_cards.map(c => renderCardHtml(c)).join('');
        } else {
            tableLabel.innerText = '桌面牌 (等待出牌 / 自由出牌)';
            tableArea.innerHTML = '<span style="color: rgba(255,255,255,0.4); font-size: 0.9rem;">目前桌面無牌</span>';
        }

        if (state.my_hand) {
            cachedHand = state.my_hand;
            const handArea = document.getElementById('my-hand-area');
            handArea.innerHTML = cachedHand.map(c => {
                const isSel = selectedCards.has(c);
                return renderCardHtml(c, isSel, `toggleCard('${c}')`);
            }).join('');
        }

        const btnStart = document.getElementById('btn-start');
        const btnPlay = document.getElementById('btn-play');
        const btnPass = document.getElementById('btn-pass');

        if (state.status === 'waiting') {
            btnStart.style.display = state.is_host ? 'inline-block' : 'none';
            btnPlay.style.display = 'none';
            btnPass.style.display = 'none';
        } else if (state.status === 'playing') {
            btnStart.style.display = 'none';
            btnPlay.style.display = 'inline-block';
            btnPass.style.display = 'inline-block';
            
            const isMyTurn = state.is_my_turn;
            btnPlay.disabled = !isMyTurn;
            btnPass.disabled = !isMyTurn;
            btnPlay.style.opacity = isMyTurn ? '1' : '0.5';
            btnPass.style.opacity = isMyTurn ? '1' : '0.5';
        } else {
            btnStart.style.display = 'none';
            btnPlay.style.display = 'none';
            btnPass.style.display = 'none';
            if (state.winner) {
                tableLabel.innerText = `🎉 遊戲結束！贏家: ${state.winner}`;
            }
        }

        const logBox = document.getElementById('log-box');
        logBox.innerHTML = state.log.map(l => `<div>${l}</div>`).join('');
        logBox.scrollTop = logBox.scrollHeight;
    }

    function renderCardHtml(cardStr, isSelected = false, onclickAttr = '') {
        const isRed = cardStr.includes('H') || cardStr.includes('D');
        const rank = cardStr.slice(0, -1);
        const suitChar = cardStr.slice(-1);
        const suitSymbols = { 'C': '♣', 'D': '♦', 'H': '♥', 'S': '♠' };
        const symbol = suitSymbols[suitChar] || suitChar;

        return `<div class="card ${isRed ? 'red' : ''} ${isSelected ? 'selected' : ''}" onclick="${onclickAttr}">
            <span>${rank}</span>
            <span style="font-size: 1.5rem; text-align: center;">${symbol}</span>
            <span style="transform: rotate(180deg);">${rank}</span>
        </div>`;
    }

    function toggleCard(card) {
        if (selectedCards.has(card)) {
            selectedCards.delete(card);
        } else {
            selectedCards.add(card);
        }
        const handArea = document.getElementById('my-hand-area');
        handArea.innerHTML = cachedHand.map(c => {
            const isSel = selectedCards.has(c);
            return renderCardHtml(c, isSel, `toggleCard('${c}')`);
        }).join('');
    }

    function sortMyHand() {
        const rankMap = {'3':1,'4':2,'5':3,'6':4,'7':5,'8':6,'9':7,'10':8,'J':9,'Q':10,'K':11,'A':12,'2':13};
        const suitMap = {'C':1,'D':2,'H':3,'S':4};
        cachedHand.sort((a,b) => {
            const ra = rankMap[a.slice(0, -1)] || 0;
            const rb = rankMap[b.slice(0, -1)] || 0;
            if (ra !== rb) return ra - rb;
            return suitMap[a.slice(-1)] - suitMap[b.slice(-1)];
        });
        const handArea = document.getElementById('my-hand-area');
        handArea.innerHTML = cachedHand.map(c => {
            const isSel = selectedCards.has(c);
            return renderCardHtml(c, isSel, `toggleCard('${c}')`);
        }).join('');
    }

    function copyRoomLink() {
        navigator.clipboard.writeText(currentRoomId);
        showToast('房號已複製到剪貼簿');
    }

    window.onload = () => {
        if (currentRoomId && currentPlayerId) {
            enterGameUI();
            pollState();
        }
        pollInterval = setInterval(pollState, 1500);
    };
</script>
</body>
</html>
"""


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
        elif path == '/api/room/state':
            room_id = query.get('room_id', [''])[0]
            player_id = query.get('player_id', [''])[0]
            try:
                state = get_room_state(room_id, player_id)
                self._send_json(200, state)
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
                result = create_single_player_game(nickname)
                self._send_json(200, result)
            elif path == '/api/room/join':
                room_id = body.get('room_id', '')
                nickname = body.get('nickname', '玩家')
                result = join_or_create_room(room_id, nickname)
                self._send_json(200, result)
            elif path == '/api/room/start':
                room_id = body.get('room_id', '')
                player_id = body.get('player_id', '')
                result = start_room_game(room_id, player_id)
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
# 5. 主程式執行入口
# ==========================================
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="台灣大老二 (Big Two) 伺服器")
    parser.add_argument('--host', default='127.0.0.1', help='綁定IP位址')
    parser.add_argument('--port', type=int, default=8768, help='監聽連接埠')
    args = parser.parse_args()

    server = create_server(host=args.host, port=args.port)
    print(f"==================================================")
    print(f" 台灣大老二 (Big Two) 伺服器已啟動！")
    print(f" 網頁前端請訪問: http://{args.host}:{args.port}")
    print(f"==================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n伺服器正在關閉...")
        server.server_close()
# 台灣大老二：超級英雄爆笑對戰版 (Superhero Big Two Arena)

支援**單人 AI 超級英雄對戰**與**多人即時房間連線**的單檔全端網頁遊戲（零外部相依套件、內建精緻 SVG 英雄漫畫頭像與 Web Audio 合成音效）。

## 特色亮點
- **8 位爆笑超級英雄選角**：超人克拉克、蝙蝠俠老布、神力女超人、蜘蛛小子彼得、鋼鐵富豪東尼、死侍嘴砲韋德、小丑狂笑傑克、閃電快手巴里，各自擁有專屬漫畫頭像與動態出牌嗆聲台詞。
- **「從誰飛到桌面」動態飛牌演出**：四家方位賭桌（本尊、左家、對家、右家），每次出牌皆從該玩家英雄席位飛向中央桌面並標註出牌者與牌型；打出鐵支、同花順、一條龍或黑桃大老二 (`2♠`) 時觸發漫畫爆炸特效與震動音效。
- **正宗台灣大老二規則與智慧 AI**：
  - 完整支援 `A-2-3-4-5`（最小順）、`2-3-4-5-6`（最大順）、葫蘆、鐵支、同花順（怪物牌可壓單張/對子）與十三張一條龍。
  - AI 支援五張組合領出與壓制、拉警報封門與炸彈決策。
  - 內建「💡 提示出牌」、即時牌型合法預覽、點數/花色排序切換、台灣加倍計分結算（8/10/13 張加倍、老二未出加倍）與原房「🔄 再來一局」。

## Deploy to Render (Free Tier)
1. Connect this repository on [Render](https://render.com) -> **New + -> Blueprint**.
2. Render automatically reads `render.yaml` and `Dockerfile` (Free plan, no credit card required).
3. **PR Preview 預覽上線流程**：`render.yaml` 已啟用服務層級的 `previews.generation: automatic`。每次修改可先開新分支並建立 GitHub Pull Request，Render 會自動建立獨立預覽網址（可在 PR 頁面點 **View deployment** 開啟確認），確認無誤後再 Merge 至 `main` 正式上線。

## Run Locally
```bash
python solution.py --host 0.0.0.0 --port 8768
```

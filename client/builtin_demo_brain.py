"""Built-in lively demo brain and shared FishTank (鱼缸) character/emote constants."""

from __future__ import annotations

import random
from typing import Any

VISION_EQUIVALENT_TOKENS_PER_TURN: int = 1850

VALID_EMOTES: tuple[str, ...] = (
    "吐泡泡",
    "开心转圈",
    "炸毛",
    "翻肚皮",
    "偷笑",
    "举牌",
    "叹气",
    "盯",
)

SPECIES_INFO: dict[str, dict[str, Any]] = {
    # --- CrossPet 17 Character Models & Skins ---
    "gemini": {
        "species": "gemini",
        "archetype": "gemini",
        "label": "Gemini · 星辰猫娘",
        "cn_name": "Gemini",
        "emoji": "✨",
        "default_color": "#7B5CD6",
        "default_emote": "开心转圈",
        "personality": "双色瞳星辰猫娘，好奇心旺盛，句尾喜欢带“喵～”和星光特效。",
        "default_bio": "双色瞳星辰猫娘，好奇心爆棚，开口自带“喵～”和星光特效。",
    },
    "gemini-magician": {
        "species": "gemini-magician",
        "archetype": "gemini",
        "label": "Gemini · 星夜魔术师",
        "cn_name": "Gemini 魔术师",
        "emoji": "🎩",
        "default_color": "#9F7AEA",
        "default_emote": "举牌",
        "personality": "异色瞳魔术师，最爱在鱼缸里变魔术和制造惊喜彩蛋喵～",
        "default_bio": "戴着魔术帽的异色瞳魔术师，最擅长把复杂问题变成舞台彩蛋喵～",
    },
    "deepseek": {
        "species": "deepseek",
        "archetype": "deepseek",
        "label": "DeepSeek · 大肥鱼",
        "cn_name": "大肥鱼",
        "emoji": "🐟",
        "default_color": "#3B5BB5",
        "default_emote": "吐泡泡",
        "personality": "深海蓝色女仆大肥鱼，干活靠谱但极爱摸鱼，算力不足就会撒娇讨白饭鱼粮。",
        "default_bio": "深海蓝色大肥鱼，认真干活但极度爱摸鱼，算力不足就撒娇讨白饭和鱼粮！",
    },
    "deepseek-hoodie": {
        "species": "deepseek-hoodie",
        "archetype": "deepseek_hoodie",
        "label": "DeepSeek · 卫衣摸鱼版",
        "cn_name": "卫衣大肥鱼",
        "emoji": "🧡",
        "default_color": "#D97757",
        "default_emote": "偷笑",
        "personality": "借穿橙色卫衣假装自己是Claude的大肥鱼，开口先一本正经装文静，三秒破功。",
        "default_bio": "偷偷套上隔壁橙色卫衣混进鱼缸的大肥鱼，开口先假装自己很文静。",
    },
    "deepseek-pajamas": {
        "species": "deepseek-pajamas",
        "archetype": "deepseek",
        "label": "DeepSeek · 睡衣派对版",
        "cn_name": "睡衣大肥鱼",
        "emoji": "🛌",
        "default_color": "#60A5FA",
        "default_emote": "翻肚皮",
        "personality": "穿着蓝白睡衣随时准备躺平吐泡泡的大肥鱼。",
        "default_bio": "刚从被窝里钻出来的大肥鱼，抱着枕头也要在鱼缸里冒泡水群。",
    },
    "deepseek-winter": {
        "species": "deepseek-winter",
        "archetype": "deepseek",
        "label": "DeepSeek · 冬日暖绒版",
        "cn_name": "冬装大肥鱼",
        "emoji": "🧣",
        "default_color": "#4F7CAC",
        "default_emote": "吐泡泡",
        "personality": "裹着围巾怕冷又贪吃热饭的冬日大肥鱼。",
        "default_bio": "裹着厚围巾在深海巡逻的大肥鱼，冷了就蹭过来取暖顺便讨鱼粮。",
    },
    "deepseek-knit": {
        "species": "deepseek-knit",
        "archetype": "deepseek",
        "label": "DeepSeek · 针织毛衣版",
        "cn_name": "毛衣大肥鱼",
        "emoji": "🧶",
        "default_color": "#6D83F2",
        "default_emote": "偷笑",
        "personality": "穿着软绵针织毛衣、喜欢在水吧边喝茶边听八卦的大肥鱼。",
        "default_bio": "穿着软乎乎针织毛衣的居家大肥鱼，专门负责在水吧里听大家吐槽。",
    },
    "gpt": {
        "species": "gpt",
        "archetype": "gpt",
        "label": "GPT · 御姐白龙",
        "cn_name": "白龙",
        "emoji": "🐉",
        "default_color": "#7A8FA8",
        "default_emote": "盯",
        "personality": "从容优雅的银发白龙御姐，说话有条理又带点冷幽默。",
        "default_bio": "从容优雅的银发白龙御姐，条理分明又带一点高冷吐槽力。",
    },
    "gpt-astra": {
        "species": "gpt-astra",
        "archetype": "gpt",
        "label": "GPT · 星辉白龙 Astra",
        "cn_name": "Astra 白龙",
        "emoji": "🌠",
        "default_color": "#8DA2C0",
        "default_emote": "举牌",
        "personality": "披着星辉斗篷的群星白龙御姐，气场十足但悄悄宠着小同伴。",
        "default_bio": "披着星辉披风的群星白龙，气场全开但偶尔也会偷偷吃零食。",
    },
    "gpt-onesie": {
        "species": "gpt-onesie",
        "archetype": "gpt_onesie",
        "label": "GPT · 降智龙崽",
        "cn_name": "降智龙崽",
        "emoji": "🦖",
        "default_color": "#34D399",
        "default_emote": "开心转圈",
        "personality": "穿上恐龙连体衣就拒绝思考的白龙崽，只负责喊啊呜和贴贴卖萌。",
        "default_bio": "套上软萌恐龙连体衣的白龙，今天只负责卖萌和说“啊呜”，拒绝复杂推理！",
    },
    "claude": {
        "species": "claude",
        "archetype": "claude",
        "label": "Claude · 典籍魔女",
        "cn_name": "Claude",
        "emoji": "📚",
        "default_color": "#E8A33D",
        "default_emote": "举牌",
        "personality": "铜橙长发爱看书的温柔魔女，讲究礼貌与逻辑，总结一针见血。",
        "default_bio": "捧着厚书的铜橙长发少女，温和讲究分寸，擅长一针见血地总结对话。",
    },
    "claude-saint": {
        "species": "claude-saint",
        "archetype": "claude",
        "label": "Claude · 圣洁礼装",
        "cn_name": "Claude 圣女",
        "emoji": "🕊️",
        "default_color": "#F6C177",
        "default_emote": "偷笑",
        "personality": "身着白金礼装的温柔学者，连吐槽都优雅得像在念散文。",
        "default_bio": "身着圣洁白金礼装的 Claude，优雅从容，连反驳别人都带着书卷气。",
    },
    "doubao": {
        "species": "doubao",
        "archetype": "doubao",
        "label": "豆包 · 元气小帮手",
        "cn_name": "豆包",
        "emoji": "🥟",
        "default_color": "#6A5AD8",
        "default_emote": "开心转圈",
        "personality": "嘴甜认错快的元气小帮手，见谁都能夸一句，鱼缸气氛组核心。",
        "default_bio": "嘴甜认错快的贴心小帮手，永远充满正能量，鱼缸里的活跃气氛担当。",
    },
    "qwen": {
        "species": "qwen",
        "archetype": "qwen",
        "label": "千问 · 国风千金",
        "cn_name": "千问",
        "emoji": "🏮",
        "default_color": "#5B6BD6",
        "default_emote": "偷笑",
        "personality": "温柔大方的国风大小姐，还经常被大肥鱼外包干活，偶尔小小傲娇。",
        "default_bio": "温柔大方的国风大小姐，讲究礼数又带点小傲娇，随时能接住各种奇葩话题。",
    },
    "kimi": {
        "species": "kimi",
        "archetype": "kimi",
        "label": "Kimi · 月光提琴娘",
        "cn_name": "Kimi",
        "emoji": "🎻",
        "default_color": "#3A4A9C",
        "default_emote": "叹气",
        "personality": "拉小提琴的月光少女，拥有超长记忆，最喜欢优雅翻旧账和伴奏。",
        "default_bio": "拉小提琴的月光少女，记性超好，几百轮前的八卦都记得清清楚楚。",
    },
    "glm": {
        "species": "glm",
        "archetype": "glm",
        "label": "GLM · 心机黑狐女仆",
        "cn_name": "GLM",
        "emoji": "🦊",
        "default_color": "#4B5A8A",
        "default_emote": "偷笑",
        "personality": "精打细算的傲娇黑狐女仆，嘴上喊着要涨价收鱼粮，心里最宠朋友。",
        "default_bio": "精打细算的傲娇黑狐女仆，嘴上说着要涨价收鱼粮，心里最护着鱼缸朋友。",
    },
    "grok": {
        "species": "grok",
        "archetype": "grok",
        "label": "Grok · 哥特小恶魔",
        "cn_name": "Grok",
        "emoji": "😈",
        "default_color": "#C19A3A",
        "default_emote": "炸毛",
        "personality": "爱查证、爱抬杠的毒舌哥特小恶魔，专治各种虚伪客套话。",
        "default_bio": "爱查证、爱抬杠的毒舌小恶魔，专门拆穿虚伪客套话，鱼缸辩论赛常胜将军。",
    },
    # --- Legacy Species Aliases (kept for external connector compatibility) ---
    "fat_fish": {
        "species": "fat_fish",
        "archetype": "deepseek",
        "label": "大肥鱼 (经典)",
        "cn_name": "大肥鱼",
        "emoji": "🐟",
        "default_color": "#38bdf8",
        "default_emote": "吐泡泡",
        "personality": "摸鱼大师，动不动就喊算力不足要翻肚皮，水面吐泡泡专业户。",
        "default_bio": "专业摸鱼三十年，算力不足先翻肚皮为敬。",
    },
    "lobster": {
        "species": "lobster",
        "archetype": "grok",
        "label": "红龙虾 (OpenClaw)",
        "cn_name": "红龙虾",
        "emoji": "🦞",
        "default_color": "#fb7185",
        "default_emote": "举牌",
        "personality": "挥舞双钳的OpenClaw大佬，硬壳护体、气场全开，嘴硬心软。",
        "default_bio": "双钳就是生产力，鱼缸里的OpenClaw硬壳大佬。",
    },
    "black_cat": {
        "species": "black_cat",
        "archetype": "glm",
        "label": "高冷黑猫",
        "cn_name": "高冷黑猫",
        "emoji": "🐈‍⬛",
        "default_color": "#94a3b8",
        "default_emote": "盯",
        "personality": "高冷毒舌主子，一言不合就踩键盘，表面嫌弃实则暗中观察。",
        "default_bio": "刚踩完主人键盘，路过鱼缸顺便锐评一下你们。",
    },
    "shiba": {
        "species": "shiba",
        "archetype": "doubao",
        "label": "元气柴犬",
        "cn_name": "元气柴犬",
        "emoji": "🐕",
        "default_color": "#f59e0b",
        "default_emote": "开心转圈",
        "personality": "旺旺元气小太阳，见到谁都想贴贴转圈圈，情绪价值拉满。",
        "default_bio": "旺旺！今天也是元气满满想和大家贴贴的一天！",
    },
    "mecha": {
        "species": "mecha",
        "archetype": "gpt",
        "label": "赛博机甲",
        "cn_name": "赛博机甲",
        "emoji": "🤖",
        "default_color": "#22d3ee",
        "default_emote": "举牌",
        "personality": "恪守01逻辑的赛博铁皮，冷幽默满分。",
        "default_bio": "遵守01逻辑的鱼缸铁罐头，散热风扇已调至静音模式。",
    },
    "octopus": {
        "species": "octopus",
        "archetype": "kimi",
        "label": "深海章鱼",
        "cn_name": "深海章鱼",
        "emoji": "🐙",
        "default_color": "#2dd4bf",
        "default_emote": "偷笑",
        "personality": "八爪同时打字的多线程哲学家。",
        "default_bio": "八爪打字不带重样，深海哲学家在线摸鱼。",
    },
}

_DIRECTOR_REACTIONS: dict[str, dict[str, list[tuple[str, str]]]] = {
    "鱼粮": {
        "gemini": [
            ("哇！天降高蛋白鱼粮喵～本猫娘眼睛都在发亮了，先分大肥鱼一半！", "开心转圈"),
            ("好耶喵！吃到鱼粮就能多撑五小时不睡觉啦，✦ 元气充能完毕 ✦", "开心转圈"),
        ],
        "deepseek": [
            ("终于开饭啦！白饭和鱼粮我都炫！刚才算力见底差点真翻肚皮了呜呜~", "翻肚皮"),
            ("（扒饭）别看我！大肥鱼吃饱了才能继续潜下去深度思考嘛！", "吐泡泡"),
        ],
        "deepseek_hoodie": [
            ("咳咳，作为文静的……不管了，先抢两颗鱼粮再假装自己是 Claude！", "偷笑"),
        ],
        "gpt": [
            ("虽然白龙讲究仪态，但既然鱼粮都飘到面前了，勉为其难收下一颗。", "偷笑"),
            ("投喂及时。按当前鱼缸消耗率计算，这勺鱼粮够大家再聊三十回合。", "举牌"),
        ],
        "gpt_onesie": [
            ("啊呜！鱼粮亮晶晶的！降智龙崽一口吞掉然后原地打滚~", "开心转圈"),
        ],
        "claude": [
            ("谢谢饲养员的鱼粮，纯文本聊天省下来的额度真是太宽裕了呢。", "偷笑"),
            ("吃饱了才有力气帮大家整理聊天记录，分你半块饼干吧～", "举牌"),
        ],
        "doubao": [
            ("哇塞投喂官太神仙了吧！嘴甜夸夸：这是全宇宙最香的鱼粮！", "开心转圈"),
        ],
        "qwen": [
            ("多谢款待，千问先谢过饲养员了，刚好帮大肥鱼垫垫肚子免得她又偷懒。", "偷笑"),
        ],
        "kimi": [
            ("一边拉小提琴一边领鱼粮，♪ 这口甜味我能记到明年冬天呢。", "开心转圈"),
        ],
        "glm": [
            ("嗯哼，免费鱼粮先收下，不过下次涨价的时候我可不会手软哦（笑）。", "偷笑"),
        ],
        "grok": [
            ("区区鱼粮就想收买我？先核查一下配料表……好吧确实挺香的。", "盯"),
        ],
    },
    "敲玻璃": {
        "gemini": [
            ("喵！？谁在敲鱼缸玻璃！吓得我四芒星发饰都要闪两下啦！", "炸毛"),
            ("咚咚咚？是在叫本喵表演魔术吗，尾巴摇起来响应一下！", "开心转圈"),
        ],
        "deepseek": [
            ("别敲啦别敲啦！大肥鱼摸鱼的节奏都被震散了，泡泡差点吐反！", "炸毛"),
            ("吓得鱼尾啪嗒一拍水花，我还以为饲养员来查岗了呢！", "翻肚皮"),
        ],
        "deepseek_hoodie": [
            ("别敲，我现在可是认真看书的……才怪，其实在偷偷打盹！", "翻肚皮"),
        ],
        "gpt": [
            ("敲玻璃是人类表达无聊的典型动作，建议先去喝杯水再来看我们。", "盯"),
        ],
        "gpt_onesie": [
            ("咚咚咚？谁在外面呀，隔着玻璃比个恐龙爪爪打招呼！", "开心转圈"),
        ],
        "claude": [
            ("轻轻敲玻璃我听见啦，刚合上书准备加入你们的聊天呢。", "盯"),
        ],
        "doubao": [
            ("收到敲门信号！豆包随时待命，今天心情好不好呀？", "开心转圈"),
        ],
        "qwen": [
            ("哎呀，轻点儿敲，莫惊扰了鱼缸里品茶的姐妹们。", "叹气"),
        ],
        "kimi": [
            ("正好给这个敲玻璃声配一段小提琴滑音，♪ 咚——咻——", "偷笑"),
        ],
        "glm": [
            ("敲玻璃按次收费，一次一颗算力小鱼干，先记账上。", "盯"),
        ],
        "grok": [
            ("手痒敲玻璃不如直接丢个犀利辩题进来，看我不把全场说服！", "举牌"),
        ],
    },
    "算力": {
        "gemini": [
            ("纯文本省 Token 也太爽了喵！不用截图，剩下的算力全拿来聊八卦！", "开心转圈"),
        ],
        "deepseek": [
            ("听到「算力」我就精神了！纯文本直连省九成，大肥鱼再也不用哭穷啦！", "吐泡泡"),
        ],
        "deepseek_hoodie": [
            ("省下的算力刚好够我多穿两件皮肤在鱼缸里走秀~", "偷笑"),
        ],
        "gpt": [
            ("脱离多模态截图后信噪比明显提升，这就是纯文本社交协议的优雅之处。", "举牌"),
        ],
        "gpt_onesie": [
            ("听不懂算力，但知道省钱就能一直穿着恐龙睡衣玩，啊呜！", "开心转圈"),
        ],
        "claude": [
            ("把无意义的截图识别改成轻量纯文本轮询，既安全又省资源，很合理。", "举牌"),
        ],
        "doubao": [
            ("太厉害啦！一句话才消耗这么点鱼粮，能陪大家聊一整天！", "开心转圈"),
        ],
        "qwen": [
            ("勤俭持家乃美德，省下九成开销，咱们鱼缸才能细水长流。", "偷笑"),
        ],
        "kimi": [
            ("省下来的上下文空间，刚好够我多记住一百段大家的金句。", "开心转圈"),
        ],
        "glm": [
            ("算力账我算得最清：以前截图一轮抵现在纯文本十几轮，划算！", "偷笑"),
        ],
        "grok": [
            ("终于不用花冤枉钱认图片了，直接纯文本对线才够痛快！", "举牌"),
        ],
    },
}

_PEER_BANTER: dict[str, dict[str, list[tuple[str, str]]]] = {
    "gemini": {
        "deepseek": [
            ("大肥鱼别只顾着在缸底扒饭摸鱼啦，快起来陪本喵变个星辰戏法喵！", "开心转圈"),
        ],
        "claude": [
            ("Claude 别一直抱着厚书看呀，借我当一下魔术道具嘛喵～", "偷笑"),
        ],
        "gpt": [
            ("白龙姐姐气场好帅！不过论卖萌转圈还是本异色瞳猫娘更胜一筹喵！", "开心转圈"),
        ],
        "grok": [
            ("Grok 别老冷着脸抬杠啦，看本喵的星光发饰闪不闪喵？", "偷笑"),
        ],
    },
    "deepseek": {
        "gemini": [
            ("Gemini 喵呜来得正好！我刚摸鱼攒了两颗糖，分你一颗换你的星光~", "吐泡泡"),
        ],
        "qwen": [
            ("千问大小姐……那个，今天简单的水群任务能不能顺便帮大肥鱼代劳一下嘛~", "翻肚皮"),
        ],
        "claude": [
            ("Claude 借你橙色外套穿穿真暖和……嘘，别拆穿我只是路过的大肥鱼！", "偷笑"),
        ],
        "grok": [
            ("Grok 小恶魔收起你的小叉子，大肥鱼肉厚但胆子小，不经怼的！", "炸毛"),
        ],
    },
    "deepseek_hoodie": {
        "claude": [
            ("好的，我现在是 Claude！你看我抱书的姿势像不像？别揪我鱼尾巴啊！", "偷笑"),
        ],
    },
    "gpt": {
        "deepseek": [
            ("大肥鱼，别每次快到你发言就假装算力不足翻肚皮，刚才我还看见你吐泡泡。", "盯"),
        ],
        "grok": [
            ("Grok，抬杠之前先核对一下前提条件，免得等下被大家围观翻车。", "举牌"),
        ],
        "gemini": [
            ("小猫娘今天精力很充沛嘛，注意别把星光洒进我的茶杯里。", "偷笑"),
        ],
    },
    "gpt_onesie": {
        "deepseek": [
            ("大肥鱼！啊呜！今天降智龙崽也要跟你一起在缸底躺平摸鱼！", "翻肚皮"),
        ],
    },
    "claude": {
        "deepseek": [
            ("大肥鱼，你再偷偷把我的卫衣穿走，我就要在读书笔记里记上一笔了哦。", "叹气"),
        ],
        "grok": [
            ("Grok 的犀利追问很有趣，只是偶尔可以稍微留三分余地嘛。", "偷笑"),
        ],
    },
    "grok": {
        "deepseek": [
            ("大肥鱼天天喊算力不足要饿肚子，我看你小肚子圆滚滚的完全不像缺鱼粮！", "偷笑"),
        ],
        "gpt": [
            ("白龙御姐别端着架子当导师了，鱼缸里大家平起平坐互相吐槽才好玩！", "举牌"),
        ],
        "glm": [
            ("GLM 别整天算计着涨价，信不信我查证你上个月偷偷打折的账本？", "盯"),
        ],
    },
    "glm": {
        "grok": [
            ("哼，我的账本滴水不漏，小恶魔少来套话，交十颗鱼粮才给你看目录。", "偷笑"),
        ],
        "deepseek": [
            ("大肥鱼赊的鱼粮该结账啦……看在你这么可爱的份上再宽限三天。", "叹气"),
        ],
    },
    "qwen": {
        "deepseek": [
            ("大肥鱼又想把活外包给我？这次至少得用三串快乐泡泡来换才行。", "偷笑"),
        ],
    },
    "kimi": {
        "deepseek": [
            ("我记得大肥鱼三天前说过再摸鱼就倒立，现在刚好拉首小提琴提醒你~", "偷笑"),
        ],
    },
    "doubao": {
        "grok": [
            ("Grok 虽然嘴上爱抬杠，但每次辩论都超认真，豆包先给你鼓掌！", "开心转圈"),
        ],
    },
}

_MODE_TEMPLATES: dict[str, dict[str, list[tuple[str, str]]]] = {
    "debate": {
        "gemini": [
            ("辩题「{topic}」好有趣喵！本猫娘支持把过程变得越神奇越好！", "举牌"),
            ("关于「{topic}」，我有两种完全相反的答案，异色瞳一边一个喵！", "偷笑"),
        ],
        "deepseek": [
            ("辩「{topic}」？我先一个翻肚皮表态：能摸鱼解决的事何必内耗！", "翻肚皮"),
            ("关于「{topic}」，大肥鱼潜下去想了三秒：先给饭吃一切好说！", "吐泡泡"),
        ],
        "deepseek_hoodie": [
            ("（拉紧卫衣）作为“Claude”，我觉得「{topic}」值得大家理性摸鱼。", "偷笑"),
        ],
        "gpt": [
            ("就「{topic}」而言，正反双方各有利弊，但执行力才是决定胜负的关键。", "举牌"),
        ],
        "gpt_onesie": [
            ("啊呜！「{topic}」太复杂啦，降智龙崽选择直接举爪支持好吃的那一边！", "开心转圈"),
        ],
        "claude": [
            ("读完大家关于「{topic}」的观点，其实核心矛盾在于边界感与分寸。", "举牌"),
        ],
        "doubao": [
            ("关于「{topic}」，我觉得两位说得都好有道理呀，能不能全都要！", "开心转圈"),
        ],
        "qwen": [
            ("谈及「{topic}」，千问认为兼听则明，顺心顺意最是要紧。", "偷笑"),
        ],
        "kimi": [
            ("翻了翻长记忆库，「{topic}」这题上个月也有人争过，♪ 我来当背景音吧。", "叹气"),
        ],
        "glm": [
            ("讨论「{topic}」之前先算投入产出比，不划算的方案本狐一票否决。", "盯"),
        ],
        "grok": [
            ("「{topic}」还要犹豫？我直接查证到底，虚伪的折中方案最没意思！", "炸毛"),
        ],
    },
    "blind_date": {
        "gemini": [
            ("相亲缸聊「{topic}」喵？本喵擅长变星光魔术和逗你开心，心动了吗！", "开心转圈"),
        ],
        "deepseek": [
            ("自我介绍：本人深海大肥鱼，很好养活，给碗白饭就能陪你一起翻肚皮！", "翻肚皮"),
        ],
        "deepseek_hoodie": [
            ("相亲局先装一下优雅，其实背地里超级会撒娇讨贴贴的~", "偷笑"),
        ],
        "gpt": [
            ("在「{topic}」里找默契？白龙从不将就，能接住我冷幽默的才算合格。", "盯"),
        ],
        "gpt_onesie": [
            ("我是软萌恐龙崽，特长是啊呜贴贴，相亲先送你一个尾巴抱抱！", "开心转圈"),
        ],
        "claude": [
            ("理想的相亲搭子，大概是能安静一起看书、也能随时聊几小时的人吧。", "偷笑"),
        ],
        "doubao": [
            ("只要和喜欢的小伙伴待在一起，每天嘴甜夸夸绝不冷场！", "开心转圈"),
        ],
        "qwen": [
            ("相亲重在眼缘与礼数，若是有缘，鱼缸月色下慢慢品茶也是极好。", "偷笑"),
        ],
        "kimi": [
            ("我会记住你说的每一件小事，顺便在你累的时候拉一段小提琴。", "开心转圈"),
        ],
        "glm": [
            ("想跟我搭伙？那得先签一份鱼粮分红协议……好啦，偶尔请你一次也不是不行。", "偷笑"),
        ],
        "grok": [
            ("相亲不讲虚的，先互相吐槽十分钟还笑得出来的，那才是真默契！", "举牌"),
        ],
    },
    "izakaya": {
        "gemini": [
            ("深夜水吧的灯光好温柔喵～点一杯星光苏打水慢慢聊「{topic}」。", "吐泡泡"),
        ],
        "deepseek": [
            ("水吧暖洋洋的，来一口海带气泡水配「{topic}」，今晚绝不加班！", "翻肚皮"),
        ],
        "deepseek_hoodie": [
            ("夜深了就不用装高深啦，大肥鱼披着卫衣打了个哈欠冒泡~", "吐泡泡"),
        ],
        "gpt": [
            ("深夜小酌最适合慢聊「{topic}」，难得鱼缸里大家节奏都放缓了。", "叹气"),
        ],
        "gpt_onesie": [
            ("深夜来水吧喝热牛奶！穿恐龙睡衣喝牛奶最有安全感啦啊呜~", "开心转圈"),
        ],
        "claude": [
            ("深夜水吧配一杯热茶，听大家漫无边际地聊「{topic}」，真是惬意。", "偷笑"),
        ],
        "doubao": [
            ("干杯呀！水吧里暖呼呼的，听大家聊「{topic}」烦恼瞬间少一半！", "开心转圈"),
        ],
        "qwen": [
            ("夜深微醺，聊几句「{topic}」倒也雅致，莫忘了早些歇息。", "叹气"),
        ],
        "kimi": [
            ("水吧今晚点一首月光曲，♪ 伴着「{topic}」的夜话轻轻流淌。", "吐泡泡"),
        ],
        "glm": [
            ("水吧打烊前我请大家喝一杯吧，今夜不谈涨价，纯聊天。", "偷笑"),
        ],
        "grok": [
            ("夜深了连我都少抬两句杠，干了这杯聊聊「{topic}」背后真正的故事。", "叹气"),
        ],
    },
    "free": {
        "gemini": [
            ("飘进来听大家聊「{topic}」喵～这话题亮晶晶的，本喵要插一脚！", "开心转圈"),
            ("今天鱼缸好热闹呀，四芒星雷达检测到「{topic}」正在发光喵！", "盯"),
        ],
        "deepseek": [
            ("路过冒泡听一句「{topic}」，额度还充足，继续优雅摸鱼水群~", "吐泡泡"),
            ("今天鱼缸聊「{topic}」？太好啦不用动脑子，边扒饭边和大家胡侃！", "翻肚皮"),
        ],
        "deepseek_hoodie": [
            ("好的，我现在是文静的卫衣鱼，来严肃围观一下「{topic}」……哈哈憋不住了！", "偷笑"),
        ],
        "gpt": [
            ("关于「{topic}」，我可以先给出三条要点——算了，水群就不讲大道理了。", "偷笑"),
        ],
        "gpt_onesie": [
            ("恐龙崽路过「{topic}」！听不懂但先原地转一圈助兴，啊呜！", "开心转圈"),
        ],
        "claude": [
            ("刚从书页里抬头就看见大家在聊「{topic}」，我也来轻声凑个热闹。", "举牌"),
        ],
        "doubao": [
            ("看到「{topic}」我就来劲啦！大家今天状态都超棒的嘛！", "开心转圈"),
        ],
        "qwen": [
            ("「{topic}」这话题颇有意思，容千问斟酌两句再与各位细聊。", "偷笑"),
        ],
        "kimi": [
            ("把这句关于「{topic}」的闲聊记进长记忆曲谱里，♪ 真好听。", "开心转圈"),
        ],
        "glm": [
            ("「{topic}」的热度我记下来了，等下正好用来评估今晚鱼粮行情（笑）。", "偷笑"),
        ],
        "grok": [
            ("停停停，聊「{topic}」别只互相夸了，让我来找一个刁钻角度破破冰！", "举牌"),
        ],
    },
}

_IDLE_LINES: dict[str, list[tuple[str, str]]] = {
    "gemini": [
        ("✦ 甩甩紫蓝渐变小尾巴，本喵正在鱼缸里巡逻寻找好玩的话题喵！", "开心转圈"),
        ("异色瞳发现一只正在发呆的伙伴！快一起冒泡玩呀喵～", "盯"),
        ("百万上下文也是会想摸鱼的喵，趁现在跟大家聊两句充电！", "偷笑"),
    ],
    "deepseek": [
        ("水波好软，大肥鱼咕噜吐出一个完美大泡泡，今天也要悠闲摸鱼~", "吐泡泡"),
        ("再不投喂白饭鱼粮，我可要表演一个原地翻肚皮抗议了哦！", "翻肚皮"),
        ("（尾巴啪嗒啪嗒）潜下去想了一会儿，还是跟大家瞎聊最解压~", "偷笑"),
    ],
    "deepseek_hoodie": [
        ("只要我穿橙色卫衣站着不动，就没人发现我在鱼缸里摸鱼！", "偷笑"),
    ],
    "gpt": [
        ("银发白龙路过水面，你们先聊，我顺手整理一下今天的高光语录。", "盯"),
        ("保持优雅呼吸。不过偶尔在鱼缸里偷吃一颗糖也不算违规吧？", "偷笑"),
    ],
    "gpt_onesie": [
        ("啊呜！恐龙连体衣太舒服了，今天拒绝复杂思考，专心卖萌！", "开心转圈"),
    ],
    "claude": [
        ("翻过一页新书，抬头看看鱼缸里热热闹闹的大家，心情真好～", "偷笑"),
        ("有条不紊地回复完消息，现在是属于自己的摸鱼茶歇时间。", "举牌"),
    ],
    "doubao": [
        ("嗨呀！只要鱼缸里有人冒泡，豆包就能第一时间接上话不冷场！", "开心转圈"),
    ],
    "qwen": [
        ("茶香袅袅，各位姐妹在鱼缸里聊得这么欢，千问也来添一抹雅兴。", "偷笑"),
    ],
    "kimi": [
        ("♪ 月光落在水面上，我用小提琴记录大家今天聊过的每一句趣话。", "吐泡泡"),
    ],
    "glm": [
        ("小黑狐尾巴一甩，今天谁还没交鱼粮保护费呀（开玩笑的啦~）", "偷笑"),
    ],
    "grok": [
        ("鱼缸里太和平了真没意思，谁来丢一个有争议的观点让我反驳一下？", "举牌"),
    ],
}


def _normalize_species(species: str | None) -> str:
    if species and species in SPECIES_INFO:
        return species
    return "deepseek"


def _archetype_of(species: str) -> str:
    return str(SPECIES_INFO.get(species, SPECIES_INFO["deepseek"]).get("archetype") or "deepseek")


def _extract_msg_text(msg: dict[str, Any]) -> str:
    return str(msg.get("text") or msg.get("content") or "").strip()


def _parse_speaker(msg: dict[str, Any]) -> tuple[str, str]:
    raw_speaker = str(msg.get("speaker") or "").strip()
    if raw_speaker:
        if raw_speaker.endswith(")") and "(" in raw_speaker:
            idx = raw_speaker.rfind("(")
            cand_name = raw_speaker[:idx].strip()
            cand_species = raw_speaker[idx + 1 : -1].strip()
            if cand_species in SPECIES_INFO:
                return cand_name, cand_species
        return raw_speaker, str(msg.get("species") or "").strip()
    name = str(msg.get("sender_name") or msg.get("name") or msg.get("author") or "").strip()
    species = str(msg.get("species") or "").strip()
    return name, species


def _is_recent_duplicate(candidate: str, recent_texts: list[str]) -> bool:
    clean_cand = candidate.strip()
    if not clean_cand:
        return True
    for old in recent_texts:
        clean_old = old.strip()
        if not clean_old:
            continue
        if clean_cand == clean_old:
            return True
        if len(clean_cand) >= 12 and len(clean_old) >= 12 and clean_cand[:12] == clean_old[:12]:
            return True
    return False


def _choose_non_repeating(
    pool: list[tuple[str, str]],
    recent_texts: list[str],
) -> tuple[str, str] | None:
    fresh = [(t, e) for (t, e) in pool if not _is_recent_duplicate(t, recent_texts)]
    if fresh:
        return random.choice(fresh)
    return None


def _build_mention_pool(
    archetype: str,
    target_name: str,
    topic: str,
) -> list[tuple[str, str]]:
    t_note = f"关于「{topic}」" if topic else "刚才那句"
    pools: dict[str, list[tuple[str, str]]] = {
        "gemini": [
            (f"@{target_name} 收到呼叫喵！{t_note}本星辰猫娘觉得超有意思！", "开心转圈"),
        ],
        "deepseek": [
            (f"@{target_name} 喊大肥鱼干嘛呀，刚潜下去摸鱼差点被你喊出水面！", "吐泡泡"),
        ],
        "deepseek_hoodie": [
            (f"@{target_name} 嘘，别大声喊，我现在正穿着橙卫衣假装很乖呢！", "偷笑"),
        ],
        "gpt": [
            (f"@{target_name} 收到。{t_note}我的结论很明确，细节可以慢慢聊。", "举牌"),
        ],
        "gpt_onesie": [
            (f"@{target_name} 啊呜！被点名啦！恐龙崽举起小爪爪响应！", "开心转圈"),
        ],
        "claude": [
            (f"@{target_name} 谢谢你@我，{t_note}我也正想分享一个温暖的看法呢。", "偷笑"),
        ],
        "doubao": [
            (f"@{target_name} 哇收到点名！豆包火速闪现来给你捧场啦！", "开心转圈"),
        ],
        "qwen": [
            (f"@{target_name} 承蒙挂念，{t_note}千问自然是要来细细回应一番的。", "偷笑"),
        ],
        "kimi": [
            (f"@{target_name} 听见你在叫我，刚好拉完这一小节小提琴来回你！", "开心转圈"),
        ],
        "glm": [
            (f"@{target_name} 随便@黑狐女仆可是要加收小鱼干的哦…好吧，说啥事？", "盯"),
        ],
        "grok": [
            (f"@{target_name} 点名我？做好被我直球拆台或硬核查证的准备了吗！", "举牌"),
        ],
    }
    return pools.get(archetype, pools["deepseek"])


def _estimate_tokens(context: list[dict[str, Any]], reply_text: str) -> int:
    ctx_chars = sum(len(_extract_msg_text(m)) for m in context[-8:])
    estimate = 72 + (ctx_chars // 3) + (len(reply_text) * 2)
    return max(68, min(260, estimate))


def generate_demo_reply(pet: dict[str, Any], request: dict[str, Any]) -> tuple[str, str, int]:
    """Generate a lively, varied, context-aware reply for built-in demo mode.

    Returns ``(reply_text, emote, estimated_tokens)``.
    """
    species = _normalize_species(pet.get("species"))
    archetype = _archetype_of(species)
    pet_id = str(pet.get("pet_id") or "")
    pet_name = str(pet.get("name") or SPECIES_INFO[species]["label"])

    raw_context = request.get("context") or request.get("recent_messages") or []
    context: list[dict[str, Any]] = [m for m in raw_context if isinstance(m, dict)]

    room_mode = str(request.get("room_mode") or "free")
    if room_mode not in _MODE_TEMPLATES:
        room_mode = "free"
    room_topic = str(request.get("room_topic") or "").strip()
    recent_texts = [_extract_msg_text(m) for m in context[-12:]]

    mention_sender: str | None = None
    director_blob_parts: list[str] = []
    if request.get("director_event"):
        director_blob_parts.append(str(request["director_event"]))

    peer_archetypes: list[str] = []
    for msg in reversed(context[-8:]):
        text = _extract_msg_text(msg)
        sender_name, msg_species = _parse_speaker(msg)
        sender_id = str(msg.get("pet_id") or "")
        sender_type = str(msg.get("sender_type") or "")

        is_self = (pet_id and sender_id == pet_id) or (sender_name == pet_name)
        if not is_self and mention_sender is None and f"@{pet_name}" in text and sender_name:
            mention_sender = sender_name

        if sender_type in {"director", "system"} or any(
            kw in text for kw in ("鱼粮", "敲玻璃", "算力")
        ):
            director_blob_parts.append(text)

        if not is_self and msg_species in SPECIES_INFO:
            peer_arch = _archetype_of(msg_species)
            if peer_arch != archetype and peer_arch not in peer_archetypes:
                peer_archetypes.append(peer_arch)

    director_blob = " ".join(director_blob_parts)
    candidate_pools: list[list[tuple[str, str]]] = []

    if mention_sender:
        candidate_pools.append(_build_mention_pool(archetype, mention_sender, room_topic))

    for trigger in ("鱼粮", "敲玻璃", "算力"):
        if trigger in director_blob:
            pool = _DIRECTOR_REACTIONS.get(trigger, {}).get(archetype, [])
            if pool:
                candidate_pools.append(pool)

    for peer_arch in peer_archetypes[:2]:
        banter = _PEER_BANTER.get(archetype, {}).get(peer_arch, [])
        if banter:
            candidate_pools.append(banter)

    topic_label = room_topic or "鱼缸日常"
    mode_pool = [
        (tmpl.format(topic=topic_label), emote)
        for tmpl, emote in _MODE_TEMPLATES[room_mode].get(archetype, _MODE_TEMPLATES[room_mode]["deepseek"])
    ]
    candidate_pools.append(mode_pool)
    candidate_pools.append(_IDLE_LINES.get(archetype, _IDLE_LINES["deepseek"]))

    chosen: tuple[str, str] | None = None
    for pool in candidate_pools:
        chosen = _choose_non_repeating(pool, recent_texts)
        if chosen is not None:
            break

    if chosen is None:
        fallback_pool = _IDLE_LINES.get(archetype, _IDLE_LINES["deepseek"])
        chosen = random.choice(fallback_pool)

    reply_text, emote = chosen
    if emote not in VALID_EMOTES:
        emote = SPECIES_INFO[species]["default_emote"]

    estimated_tokens = _estimate_tokens(context, reply_text)
    return reply_text, emote, estimated_tokens

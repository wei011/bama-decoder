#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bama-decoder 爸妈话语翻译器
把东亚父母的话逐句翻译成潜台词：愧疚牌/打压牌/控制牌/扫兴牌/比较牌/翻篇牌/面子牌，
同时识别藏在"吃了吗""多喝热水"里的、不会说出口的爱。
纯标准库，零联网，聊天记录不离开你的电脑。

用法:
  printf '我都是为你好\n你看看人家小王' | python3 bama.py
  python3 bama.py --file chat.txt
  python3 bama.py --demo
  加 --json 输出机器可读结果（给 AI 解读层用）
"""
import argparse
import json
import re
import sys

# ── 词典 ────────────────────────────────────────────────────────────────
# cat: guilt愧疚 / putdown打压 / control控制 / buzzkill扫兴 / compare比较
#      gaslight翻篇否认 / face面子 / rush催婚催生 / love藏起来的爱
# w: 该句对所属维度的权重(1-3)
RULES = [
    # ── 愧疚牌 guilt（情感勒索 FOG：恐惧/义务/愧疚）──
    dict(pat=r"为你好", cat="guilt", w=2,
         surface="关心你",
         sub="请按我的方案执行——用爱包装的否决权",
         mech="愧疚诱导 guilt-tripping：把分歧偷换成恩情问题",
         resp=("谢谢爸/妈，我知道你在担心什么。这件事让我自己试一次。",
               "你的好意我收到了，但这是我的人生课题，错了我自己承担。",
               "那肯定的，所以我这么好，都是你们的功劳呀。")),
    dict(pat=r"省吃俭用|砸锅卖铁|辛辛苦苦|起早贪黑", cat="guilt", w=3,
         surface="诉说养育辛苦",
         sub="你欠我们的——把爱折算成债务，让你不敢说'不'",
         mech="情感勒索（Susan Forward, FOG 模型）：制造亏欠感获得服从",
         resp=("我知道你们不容易，这些我都记着。",
               "你们的辛苦是真的，但我不能用一辈子顺从来还，我想用过得好来还。",
               "所以我要好好过，让你们的投资不亏本。")),
    dict(pat=r"养你这么大|白养|养了个", cat="guilt", w=3,
         surface="表达失望",
         sub="服从是养育的应付利息——恩情此刻被当成筹码",
         mech="愧疚诱导+道德绑架：恩情变武器时，爱就退场了",
         resp=("这话我听着难受。我们能不能就事论事说这件事？",
               "养育之恩我认，但恩情不该是让我闭嘴的理由。",
               "养这么大不容易，别气坏身体，先坐下慢慢说。")),
    dict(pat=r"都是为了你|要不是(为了)?你|我这辈子", cat="guilt", w=3,
         surface="强调付出",
         sub="我人生的遗憾由你负责偿还",
         mech="课题混淆（阿德勒）：把自己的人生课题转嫁给孩子",
         resp=("你们为我做的我都看在眼里。",
               "你们的人生也很重要，别把全部都押在我身上，我会喘不过气。",
               "那从今天起你们也为自己活一点，我批准了。")),
    dict(pat=r"对得起|对不起我们|良心", cat="guilt", w=2,
         surface="质问",
         sub="启动愧疚开关：先让你自觉理亏，谈判就赢了一半",
         mech="愧疚诱导：先定罪再讲理，让你在负罪感里让步",
         resp=("我不觉得这是对不对得起的问题，是我们想法不一样。",
               "我尊重你们，但尊重不等于事事听话。",
               "对得起呀，我把你们给的基因用得挺好的。")),
    dict(pat=r"不指望你|指望不上", cat="guilt", w=2,
         surface="嘴上放弃",
         sub="反话——真正的意思是'我很在意，快来在乎我'",
         mech="被动攻击 passive-aggression：用疏离表达需求",
         resp=("别这么说，你们的事就是我的事。",
               "有需要直接告诉我，我更喜欢你们直说，猜来猜去容易误会。",
               "指望得上！本人随叫随到，就是需要提前预约。")),
    dict(pat=r"求你|我给你跪下", cat="guilt", w=3,
         surface="示弱",
         sub="终极愧疚牌：地位倒挂制造的道德压强，比命令更难拒绝",
         mech="情感勒索的'自我惩罚型'：用自伤姿态逼你让步",
         resp=("别这样，我们坐下来好好说。",
               "你这样我压力很大。我可以听你说完，但决定还是要我自己做。",
               "使不得使不得，折寿的是我。")),
    # ── 打压牌 putdown ──
    dict(pat=r"就你这样|你能有什么|你也配|你还想", cat="putdown", w=3,
         surface="泼冷水",
         sub="先否定你，你就不会长出我控制不了的翅膀",
         mech="打压式教育：用贬低维持权威，代价是孩子的自我价值感",
         resp=("我知道你怕我摔跟头，但让我试试。",
               "这话很伤人。我可以接受建议，不接受人身否定。",
               "就我这样的，也是你们亲手养出来的限量款。")),
    dict(pat=r"夸你两句|就飘|骄傲什么|翘尾巴", cat="putdown", w=2,
         surface="防止骄傲",
         sub="我不是不欣赏你，我是怕表扬会让你停下——但你只听到了否定",
         mech="条件式认可：成就被承认，人不被承认",
         resp=("我需要的不是彩虹屁，是偶尔一句'干得不错'。",
               "打压不会让我更努力，只会让我不想再分享。",
               "飘一下怎么了，气球不飘就瘪了。")),
    dict(pat=r"你懂什么|小孩子懂什么|大人说话", cat="putdown", w=2,
         surface="资历压制",
         sub="辩论要输的时候，年龄是最后一张牌",
         mech="权威压制：终结对话而非赢得对话",
         resp=("那你给我讲讲，我听。",
               "我可能懂得少，但这件事发生在我身上，我有发言权。",
               "我懂的你们也不懂呀，要不咱们互相补课？")),
    dict(pat=r"一天到晚|就知道玩|不务正业|游手好闲", cat="putdown", w=2,
         surface="批评懒散",
         sub="我看不懂你的生活方式，看不懂＝不务正业",
         mech="代际认知差：新事物在旧坐标系里一律显示为'玩'",
         resp=("我在休息，休息是充电不是犯罪。",
               "我的正业你可能不熟悉，我干得还不错，改天讲给你听。",
               "这可不是玩手机，这是在进行数字化社交资产管理。")),
    dict(pat=r"那(么点|几)分|怎么才考|粗心|别人满分", cat="putdown", w=2,
         surface="关心成绩",
         sub="98分先问那2分——完美主义教育的经典开场",
         mech="缺陷聚焦：孩子学会的不是进步，是'我永远不够好'",
         resp=("我这次进步的地方是……你先听我说完这个。",
               "先看到我做对的，再谈丢的分，不然我下次不想给你看卷子。",
               "那2分是我留给自己的进步空间，战略性丢分。")),
    # ── 比较牌 compare ──
    dict(pat=r"别人家|人家的?孩子|你看看人家|你表哥|你表姐|隔壁", cat="compare", w=3,
         surface="激励你",
         sub="我在亲戚面前的排名跌了——你的KPI里有我的面子",
         mech="社会比较绑架：孩子沦为家长间军备竞赛的参赛作品",
         resp=("每个人节奏不一样，我在跑我自己的赛道。",
               "我不想活成别人家孩子，我想活成我。比较让我只想远离你们。",
               "别人家孩子是概念股，我是绩优股，长期持有才有回报。")),
    # ── 扫兴牌 buzzkill ──
    dict(pat=r"有什么好(高兴|开心|玩|看)|至于这么高兴|多大点事", cat="buzzkill", w=3,
         surface="淡定",
         sub="我已经忘了怎么庆祝——所以也见不得你庆祝",
         mech="扫兴式回应：快乐被驳回一次，下次就不再分享（情感忽视的日常形态）",
         resp=("我很开心，你就陪我开心一下嘛。",
               "我跟你分享是想让你参与我的生活，不是来听评审意见的。",
               "至于！本人的快乐阈值就这么低，省钱。")),
    dict(pat=r"钱不是这么花|乱花钱|浪费钱|这么贵", cat="buzzkill", w=2,
         surface="教你理财",
         sub="你的快乐在我的账本里是'非必要支出'",
         mech="匮乏感代际传递：他们的年代快乐确实是奢侈品",
         resp=("我预算内消费，这是我给自己的奖励。",
               "我的钱怎么花我负责。你们的节俭我尊重，也请尊重我的账本。",
               "这不叫花钱，叫拉动内需，为国出力。")),
    dict(pat=r"有这(时间|工夫)|不如多(学|看书|睡)|玩物丧志", cat="buzzkill", w=2,
         surface="劝你上进",
         sub="没有产出的时间＝浪费的时间——他们被这么算过一辈子",
         mech="工具理性内化：人生被折算成绩效表",
         resp=("这就是我给自己充电的方式。",
               "我不是机器，我需要没用但快乐的时间。",
               "科学研究说会玩的人工作效率高23%，我在为事业热身。")),
    dict(pat=r"人多有什么|旅什么游|外面有什么好", cat="buzzkill", w=2,
         surface="不理解",
         sub="我没享受过，所以判定它不值得享受",
         mech="经验边界投射：把自己人生的墙当成世界的墙",
         resp=("下次带你们一起去看看。",
               "对我来说很值得，这就够了。",
               "看人也是看风景，我看的是人间烟火大数据。")),
    # ── 控制牌 control ──
    dict(pat=r"翅膀(硬|长硬)", cat="control", w=3,
         surface="感叹你长大",
         sub="你开始有我控制不了的部分了，我害怕",
         mech="分离焦虑（父母版）：孩子独立被体验为背叛",
         resp=("翅膀硬了才能飞，飞了也会回家。",
               "我长大不是背叛你们，是你们养育的成功验收。",
               "硬了才好，风浪越大鱼越贵。")),
    dict(pat=r"不听老人言|我吃过的盐|过的桥", cat="control", w=2,
         surface="经验之谈",
         sub="用年代久远的地图，给你导航一个他们没去过的时代",
         mech="经验权威：盐吃得多，不等于懂你面前这盘菜",
         resp=("你们的经验我会参考的。",
               "时代变了，有些桥已经拆了。这条路让我自己走。",
               "盐吃多了对血压不好，咱们都少吃点。")),
    dict(pat=r"住在?这个家|吃我的|用我的|花我的钱", cat="control", w=3,
         surface="讲规矩",
         sub="经济权＝话语权——家变成需要服从换租金的旅馆",
         mech="资源控制：爱变成了有条件的合同",
         resp=("这个家我也想出力，以后水电我包了。",
               "如果吃住要拿顺从来换，那我搬出去，咱们只留爱不留账。",
               "行，那我以后按市场价交伙食费，妈牌大厨米其林三星。")),
    dict(pat=r"还能害你|我是你(爸|妈|父亲|母亲)", cat="control", w=2,
         surface="表忠心",
         sub="动机好＝方案对？不害我，但可能会挡住我",
         mech="动机-效果混淆：爱是真的，误伤也是真的",
         resp=("我知道你们不会害我，我只是想自己选。",
               "你们不会害我，但替我做的决定，后果是我来过的。",
               "正因为你是我妈/爸，我才敢跟你说真话呀。")),
    dict(pat=r"没有为什么|不许|不准|必须听|我说了算", cat="control", w=3,
         surface="立规矩",
         sub="解释权关闭——服从本身就是目的",
         mech="专制型教养（authoritarian）：高要求低回应，制造顺从或叛逆",
         resp=("我想听听为什么，说服我我就做。",
               "'没有为什么'说服不了我。我已经成年，需要理由而不是命令。",
               "遵命！不过本次服从将收取解释费一个。")),
    dict(pat=r"有什么隐私|看你手机怎么了|日记", cat="control", w=3,
         surface="关心动向",
         sub="你是我的一部分，所以不存在'你的地盘'",
         mech="边界侵入：把亲密等同于无边界（enmeshment 纠缠型家庭）",
         resp=("我没什么见不得人的，但我需要自己的空间。",
               "看我手机不会让你更了解我，只会让我把真实的自己藏得更深。",
               "手机可以给你看，但我的表情包收藏可能会吓到你。")),
    # ── 催婚牌 rush ──
    dict(pat=r"再不(结婚|嫁|娶)|没人要|嫁不出去|娶不到", cat="rush", w=3,
         surface="替你着急",
         sub="你的人生进度条在亲戚群里被实时直播，我压力很大",
         mech="社会时钟绑架：把'到点了'当成'必须了'",
         resp=("缘分的事急不来，我自己有数。",
               "婚姻是我的人生大事，为了赶进度结的婚，离的时候更麻烦。",
               "没人要？我这是限量发售，还没到发售日。")),
    dict(pat=r"抱孙子|打酱油|人家孩子都|生个|二胎", cat="rush", w=2,
         surface="憧憬天伦",
         sub="我的晚年剧本里有个角色，需要你来生",
         mech="人生剧本代际传递：他们只见过一种老年幸福的模板",
         resp=("等我准备好了，会给你们惊喜的。",
               "生孩子是我要负责二十年的事，不是给你们的交付物。",
               "先养只猫给你们练练手？")),
    dict(pat=r"结了婚就(好|懂)|生个孩子就", cat="rush", w=2,
         surface="过来人经验",
         sub="用下一个里程碑掩盖上一个问题——问题不会好，只会换阵地",
         mech="里程碑迷信：把人生阶段当解药",
         resp=("我想先把现在的日子过明白。",
               "问题不会因为结婚消失，只会两个人一起扛。我得先自己站稳。",
               "那照这个逻辑，退休就天下无敌了？")),
    # ── 翻篇牌 gaslight ──
    dict(pat=r"什么时候说过|我没说过|你记错", cat="gaslight", w=3,
         surface="记忆分歧",
         sub="否认发生过＝你的感受没有立案资格",
         mech="煤气灯效应 gaslighting：让你怀疑自己的记忆和感知",
         resp=("可能记忆有出入，但那件事对我影响很大，我想聊聊。",
               "你可以不记得，但我的感受是真实的，它需要被承认。",
               "没事，我记性好，我们家的历史我来当档案馆。")),
    dict(pat=r"开个?玩笑|当真|这么敏感|玻璃心|开不起", cat="gaslight", w=3,
         surface="缓和气氛",
         sub="伤害已发射，责任已转移——疼是你的错",
         mech="最小化 minimizing：把伤害重新包装成'你的问题'",
         resp=("这个玩笑我不觉得好笑，下次别开了。",
               "如果只有我疼，那就不是玩笑。我认真的。",
               "哈哈，那我也开个玩笑：以后这种玩笑收费。")),
    dict(pat=r"翻旧账|过去的事|都过去了|提这个干什么", cat="gaslight", w=2,
         surface="向前看",
         sub="'翻篇'的意思是：不道歉地结案",
         mech="强制和解：没有确认的伤口不会因为时间愈合，只会包浆",
         resp=("我不是要追责，我是想让你们知道我当时的感受。",
               "过去的事过不去，才需要谈。谈完才能真的翻篇。",
               "旧账也是账，咱们家账本要做平。")),
    dict(pat=r"打你|骂你|还不是因为爱|棍棒|为你才打", cat="gaslight", w=3,
         surface="解释动机",
         sub="把伤害重新标价为爱——这样施加的人就不用内疚了",
         mech="创伤合理化：'为你好式伤害'是代际创伤的主要传播途径",
         resp=("我知道你们当年也不容易。",
               "爱我可以有很多方式，打骂不在其中。我以后不会这样对我的孩子。",
               "")),
    # ── 面子牌 face ──
    dict(pat=r"脸往哪|丢不丢人|让人笑话|怎么见人", cat="face", w=2,
         surface="要面子",
         sub="你是我的社交名片——名片不能有折痕",
         mech="面子文化：孩子被当作家庭的公共形象资产",
         resp=("我又没做错事，不丢人。",
               "我的人生优先级里，'过得好'排在'看着好'前面。",
               "放心，我这张名片是烫金的，只是防伪码比较特别。")),
    dict(pat=r"家丑不可外扬|外人|别跟别人说", cat="face", w=2,
         surface="家规",
         sub="沉默是家族的防水层——也是问题的保鲜膜",
         mech="家庭系统封闭性：求助被污名化，创伤在沉默中续期",
         resp=("我找朋友聊聊，会舒服一点。",
               "找心理咨询不是家丑，是保养。车都要保养，人凭什么不行。",
               "")),
    # ── ❤️ 藏起来的爱 love ──
    dict(pat=r"吃(了|饭了)?(吗|没)|吃点什么|饿不饿", cat="love", w=2,
         surface="问吃饭",
         sub="翻译：我想你了。但我们家的字典里没有这句话",
         mech="爱的方言：东亚父母的'我爱你'常以食物为载体",
         resp=("吃了，你们也按时吃饭。", "", "")),
    dict(pat=r"多穿点|天冷|降温|多喝(热)?水|别着凉", cat="love", w=2,
         surface="天气提醒",
         sub="翻译：我控制不了你的人生了，至少让我控制你的体温",
         mech="爱的方言：担心无处安放时，会落在最具体的小事上",
         resp=("穿了穿了，你们也保暖。", "", "")),
    dict(pat=r"钱(够|还够)不?够|要不要打点钱|缺不缺钱", cat="love", w=3,
         surface="问钱",
         sub="翻译：我帮不上你的事业，但我能确保你不挨饿——这是我最后的参与感",
         mech="爱的方言：转账是很多父亲唯一会用的拥抱",
         resp=("够用，你们别省着，自己多花点。", "", "")),
    dict(pat=r"早点睡|别熬夜|注意身体", cat="love", w=2,
         surface="催睡觉",
         sub="翻译：你不在我眼皮底下，我只能担心一个宏观的你",
         mech="爱的方言：牵挂降维成作息建议",
         resp=("好，这就睡。你们也早点休息。", "", "")),
    dict(pat=r"爱吃的|给你(做|留|带)了|我不爱吃|你吃", cat="love", w=3,
         surface="让食物",
         sub="翻译：妈妈不是不爱吃虾，妈妈是更爱你（虾头文学实锤）",
         mech="爱的方言：自我牺牲式给予——他们那代人爱的默认格式",
         resp=("一起吃才香，你不吃我也不吃。", "", "")),
    dict(pat=r"到了(吗|没)|路上(慢|小心)|发个(消息|信息)|平安", cat="love", w=2,
         surface="报平安",
         sub="翻译：从你出门那刻起，我的心就一直悬着，落地一条消息才能收回来",
         mech="爱的方言：牵挂的最小可行产品",
         resp=("到了到了，勿念。", "", "")),
    dict(pat=r"家里(都|挺)好|不用(担心|挂念)|都好", cat="love", w=3,
         surface="报平安",
         sub="翻译：爸妈版'报喜不报忧'——他们怕成为你的负担",
         mech="反向情绪静音：你不敢说难，他们不敢说病",
         resp=("真有事一定要告诉我，别自己扛。", "", "")),
    dict(pat=r"什么时候回(家|来)|回来住几天", cat="love", w=3,
         surface="问归期",
         sub="翻译：想你了，日历上你回家的日子是我们的节日",
         mech="爱的方言：思念只敢以物流查询的口吻出现",
         resp=("我看下排期，这个月回去一趟。", "", "")),
]

CAT_META = {
    "guilt":    ("愧疚牌", "🎭"),
    "putdown":  ("打压牌", "🔨"),
    "compare":  ("比较牌", "⚖️"),
    "buzzkill": ("扫兴牌", "🧯"),
    "control":  ("控制牌", "🎮"),
    "rush":     ("催婚牌", "⏰"),
    "gaslight": ("翻篇牌", "🌫"),
    "face":     ("面子牌", "🀄"),
    "love":     ("藏起来的爱", "❤️"),
}
NEG_CATS = ["guilt", "putdown", "compare", "buzzkill", "control", "rush", "gaslight", "face"]

DEMO = """我都是为你好
你看看人家小王，工作找得多稳定
就你这样还想去大城市闯
我们省吃俭用供你读书容易吗
有什么好高兴的，别飘
天冷了多穿点
你再不结婚就没人要了
钱还够不够花"""


def match_line(line):
    hits = []
    for r in RULES:
        if re.search(r["pat"], line):
            hits.append(r)
    return hits


def analyze(lines):
    per_line, counts = [], {c: 0 for c in CAT_META}
    weights = {c: 0 for c in CAT_META}
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        hits = match_line(ln)
        if hits:
            best = max(hits, key=lambda r: r["w"])
            counts[best["cat"]] += 1
            weights[best["cat"]] += best["w"]
            per_line.append(dict(text=ln, cat=best["cat"], surface=best["surface"],
                                 sub=best["sub"], mech=best["mech"], resp=best["resp"]))
        else:
            per_line.append(dict(text=ln, cat=None))
    neg_w = sum(weights[c] for c in NEG_CATS)
    matched_neg = sum(counts[c] for c in NEG_CATS)
    total = len([p for p in per_line if p["cat"]]) or 1
    # 窒息指数：负面权重占比 × 强度，封顶100
    idx = min(100, int(neg_w * 100 / (total * 3)))
    love = counts["love"]
    if idx >= 70:
        level = "🔴 高压对话：这不是聊天，是审讯"
    elif idx >= 45:
        level = "🟠 中度窒息：爱是真的，压也是真的"
    elif idx >= 20:
        level = "🟡 轻度窒息：偶有暗雷，总体能聊"
    elif matched_neg > 0:
        level = "🟢 基本健康：有小刺，无大伤"
    else:
        level = "💚 无负面命中：这段对话可以裱起来"
    return dict(index=idx, level=level, counts=counts, love=love,
                lines=per_line, matched_neg=matched_neg)


def bar(n, cap=5):
    n = min(n, cap)
    return "█" * n + "░" * (cap - n)


def render(res):
    out = []
    out.append("┌── 🫁 窒息指数 ──────────────────────────────┐")
    out.append("│  窒息指数 %d/100  %s" % (res["index"], res["level"]))
    for c in NEG_CATS:
        n = res["counts"][c]
        if n:
            name, emoji = CAT_META[c]
            out.append("│  %s %s  %s %d句" % (emoji, name, bar(n), n))
    if res["love"]:
        out.append("│  ❤️ 藏起来的爱  %s %d句" % (bar(res["love"]), res["love"]))
    out.append("└──────────────────────────────────────────────┘")
    out.append("")
    out.append("【逐句翻译】")
    for p in res["lines"]:
        if not p["cat"]:
            continue
        name, emoji = CAT_META[p["cat"]]
        out.append("")
        out.append("  爸妈说：「%s」  %s %s" % (p["text"], emoji, name))
        out.append("    表面：%s" % p["surface"])
        out.append("    潜台词：%s" % p["sub"])
        out.append("    机制：%s" % p["mech"])
        if p["cat"] == "love":
            if p["resp"][0]:
                out.append("    回应：%s" % p["resp"][0])
        else:
            a, b, c = p["resp"]
            out.append("    回应三档：")
            if a:
                out.append("      🕊 顺毛：%s" % a)
            if b:
                out.append("      🧱 立边界：%s" % b)
            if c:
                out.append("      🪄 拆弹：%s" % c)
    unmatched = [p["text"] for p in res["lines"] if not p["cat"]]
    if unmatched:
        out.append("")
        out.append("【词典未命中 %d 句】%s" % (len(unmatched), " / ".join(unmatched[:5])))
    out.append("")
    out.append("【总评】")
    if res["index"] >= 45 and res["love"] > 0:
        out.append("  窒息指数 %d，但同时检测到 %d 句藏起来的爱。" % (res["index"], res["love"]))
        out.append("  这就是东亚家庭的经典配方：爱是真的，让人喘不过气也是真的。")
        out.append("  翻译的意义不是定罪，是让你听懂哪句该挡、哪句该收。")
    elif res["index"] >= 45:
        out.append("  这段对话负面浓度较高。记住：你可以爱他们，同时保护自己。")
        out.append("  高压对话里最有用的不是赢，是'不接招+立边界+及时下线'。")
    elif res["love"] >= max(1, res["matched_neg"]):
        out.append("  这段对话里爱的浓度高于火药味。东亚父母的爱经常穿着最丑的外套，")
        out.append("  今天它被翻译出来了——有空回个电话。")
    else:
        out.append("  整体温和。日常沟通里偶尔的刺，用'顺毛档'就能接住。")
    out.append("")
    out.append("【免责】词典只认文本，不认你家的完整历史。父母也是被上一代塑造的人，")
    out.append("  翻译潜台词是为了沟通，不是为了开庭。若涉及持续贬低/暴力，请寻求专业心理援助。")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--file", help="从文件读取（一行一句）")
    ap.add_argument("--json", action="store_true", help="输出JSON")
    ap.add_argument("--demo", action="store_true", help="演示模式")
    args = ap.parse_args()
    if args.demo:
        text = DEMO
    elif args.file:
        with open(args.file, encoding="utf-8") as f:
            text = f.read()
    else:
        text = sys.stdin.read()
    res = analyze(text.split("\n"))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(render(res))


if __name__ == "__main__":
    main()

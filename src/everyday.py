"""Small bilingual everyday advice engine. Standard library, local rules only.

A topic has several independent pieces of knowledge. A request for an
explanation, a beginner exercise and a recommendation need different pieces.
The caller can hand off unsupported intents when reply returns None.
"""

from __future__ import annotations
import re
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Topic:
    terms: str
    step: str
    detail: str
    reason: str
    zh: str
    more: str


# Topic aliases, practical step, elaboration, explanation, Chinese equivalents.
TOPICS = []


def cards(rows):
    for row in rows.strip().splitlines():
        if row.strip():
            TOPICS.append(Topic(*row.split("~")))


cards("""
packing|pack light|pack lighter|suitcase|carry on|luggage|行李|打包旅行~Lay out one outfit per activity and put back anything that only works once.~Wear the bulkiest shoes, pick tops that share the same two bottoms and plan a laundry stop halfway through.~Most extra luggage comes from packing separate outfits for every possible occasion.~先按活动把衣服摊开，挑两条能搭所有上衣的裤子。~最占地方的鞋穿在脚上，行程中间安排一次洗衣，能少带好几套衣服。
road trip|driving trip|自驾~Choose one place everyone really wants to see, then work backward from the time you need to get home.~Mark fuel and meal stops, agree on a driving rotation and leave room for one unexpected turnoff.~A route with a little spare time lets you enjoy the stops you discover along the way.~先挑一个大家都想去的地方，再按返程时间倒推。~沿途标好休息点，商量谁开哪一段，留段时间给路上临时发现的风景。
solo trip|solo travel|travel alone|traveling alone|travelling alone|独自旅行|一个人旅行~Try a small group walking tour early in the trip and leave the afternoon to yourself.~For dinner, a counter seat at an open kitchen gives you something to watch and an easy way to start a conversation.~A shared activity gives you company for an hour while keeping the rest of the day flexible.~第一天可以参加一场小团步行导览，下午再自己逛。~晚饭选能看见开放厨房的吧台座位，看师傅做菜也挺有意思。
travel journal|travel diary|旅行日记|旅行手帐~Give each day one small page with a ticket stub, a sketch and a line you overheard.~Add a tiny map of your favorite walk and mark where you stopped to eat.~A few sensory details can bring a trip back more vividly than a list of sights.~每天留一页，贴张车票，画个小物件，再记一句偶然听见的话。~画一张当天最喜欢的步行路线图，顺手标出吃饭的地方。
local culture|local traditions|cultural etiquette|local customs|文化习俗|当地文化~Learn a greeting and how to say thank you, then follow your host's lead on shoes, meals and photos.~Ask before photographing a person or ceremony and look for a workshop run by a local craftsperson.~Inside a small workshop you can ask what a tradition means to the people who keep it alive.~先学一句问候和谢谢，进门、吃饭时观察主人的习惯。~拍人和仪式前先问一声，想了解当地传统可以报名参加手艺人开的体验课。
no car|without a car|car free|rail trip|train trip|火车旅行|不开车~Pick a town with a walkable center and a direct train or bus home.~Check the last return departure, book a room near the station and choose one museum or riverside walk per day.~Staying on a direct route saves the best part of a short weekend for exploring.~挑一座火车直达、老城适合步行的小城。~先看末班返程车，住在车站附近，每天安排一座美术馆或一段河边散步。
travel budget|travel cheaply|budget travel|cheap trip|travel on a budget|省钱旅行|穷游~Compare the whole door-to-door cost of two destinations, including transport from the airport and local fares.~Travel midweek if you can and look for a room near transit with a kitchen.~A slightly dearer central room can save two fares and an hour every day.~把往返车票、机场接驳、住宿和市内交通一起算。~工作日出发更方便比价，住在交通站点旁能省下每天来回的时间和车费。
vacation ideas|where should i travel|weekend getaway|travel destination|旅行目的地|周末旅行~For a city break, try Lisbon for hillside walks and trams, Kyoto for gardens or Montréal for markets and cafés.~Pick the one with the easiest journey from home and build a day around one neighborhood.~Short trips feel longer when you spend less of them changing hotels.~喜欢散步可以去里斯本，想看庭院去京都，爱逛市场和咖啡馆可以选蒙特利尔。~短途优先选从家里直达的地方，一天只逛一片街区。
vegetable|vegetables|veggies|stir fry|蔬菜|炒菜~Cut the firm vegetables thinly and stir-fry them first. Add leafy greens once the firmer pieces start to soften.~Finish with a little soy sauce and vinegar, then spoon everything over rice or noodles.~Vegetables cook at different speeds, so starting the dense ones first keeps the greens bright.~把根茎类切薄先下锅，开始变软再放叶菜。~出锅前沿锅边加少量酱油和醋，盖在米饭或面条上都合适。
bitter coffee|coffee|咖啡~If the cup tastes bitter, grind a little coarser or shorten the brew. For a sour, thin cup try the opposite.~Use the same amount of coffee and water for both cups so you can taste the effect of that one change.~Very fine grounds expose more surface to water, so a long brew can extract more bitter compounds.~味道发苦就把粉磨粗一点，或缩短萃取时间。偏酸又寡淡时可以反过来试。~先固定粉量和水量，两杯只改一个条件，更容易尝出差别。
brunch|早午餐~Put out a make-your-own toast board with good bread, avocado, jam and sliced fruit.~Set out the plates and toppings ahead of time, then bring warm toast to the table in batches.~A self-serve spread lets everyone put together a plate while you sit down with them.~可以摆一桌自助吐司，搭配牛油果、果酱和切好的水果。~提前摆好餐具和配料，客人到后分批烤面包，你也能坐下一起吃。
baking bread|bake bread|bake some bread|bread dough|bread making|面包~A simple focaccia is forgiving. Mix 500 g flour, 400 g water, 7 g instant yeast and 10 g salt into a sticky dough.~Let it double, spread it in an oiled pan, rest until puffy, dimple with oiled fingers and bake at 220°C for about 20–25 minutes until golden.~Focaccia gets its shape from the pan and needs very little handling.~第一次可以做佛卡夏。混合500克面粉、400克水、7克即发干酵母和10克盐，拌成湿面团。~发到两倍大，铺入抹油的烤盘，松弛至蓬松，用手指按出小坑，220℃烤约20到25分钟至金黄。
food waste|waste less food|leftovers|meal prep|剩菜|备餐|食物浪费~Give ingredients that need using soon one visible spot at the front of the fridge.~Plan two meals around the same base, like roasted carrots in a grain bowl today and blended into soup tomorrow.~A visible use-first shelf makes it easier to plan from what you already have.~在冰箱最显眼的位置留一格，专放要先吃的食材。~围绕同一份食材安排两顿饭，比如今天用烤胡萝卜拌饭，明天打成浓汤。
salad dressing|vinaigrette|沙拉酱~Whisk a teaspoon of mustard into one tablespoon of vinegar and slowly drizzle in three tablespoons of oil while whisking.~A jar with a tight lid works too. Shake again just before serving.~Mustard helps keep tiny oil droplets dispersed through the vinegar so the dressing stays mixed longer.~先把一茶匙芥末酱和一汤匙醋拌匀，再边搅拌边慢慢加入三汤匙油。~芥末能帮细小油滴分散在醋里，上桌前装在带盖瓶里再摇一摇。
picnic|野餐~Pack hummus and crunchy vegetable wraps, apples, nuts and a flask of iced tea.~Keep wet fillings separate until you eat so the bread stays firm. A small cooler is handy for the hummus.~Wraps and whole fruit travel well and need very little cutlery.~带鹰嘴豆泥、脆蔬菜卷饼、苹果和冰茶。~湿馅装进保冷袋，吃的时候再卷，饼皮会更干爽。
meal ideas|easy dinner|quick dinner|weeknight dinner|vegetarian meals|vegan meals|晚饭吃什么|快手晚餐|素食~Try chickpea tacos with lime and cabbage, or a rice bowl with pan-fried tofu and cucumber.~For the tacos, warm canned chickpeas with cumin, mash lightly, then pile them onto tortillas and add the crunchy toppings.~Beans and tofu give a quick dinner some substance with little prep.~可以做青柠卷心菜鹰嘴豆卷饼，或者煎豆腐黄瓜盖饭。~做卷饼时把罐装鹰嘴豆和孜然一起热一下，稍微压碎，再配上脆菜。
japanese food|japanese cuisine|日本料理|日料~Try okonomiyaki for a savory cabbage pancake, kitsune udon for noodles with sweet fried tofu, or onigiri for a portable snack.~For something crisp, try vegetable tempura with dipping sauce.~Japanese cooking covers everything from delicate broths to sizzling griddle dishes.~想吃咸香的可以试大阪烧，喜欢汤面可以点狐狸乌冬面，想随手带走就买饭团。~喜欢酥脆口感还可以试蔬菜天妇罗。
""")
cards("""
birdwatching|birding|bird watching|观鸟~Look for birds near the same tree or pond for ten minutes early in the day.~Note the beak shape, size and one distinctive sound, then compare your notes with a local field guide.~Returning to one spot helps you tell regular visitors from passing migrants.~清早去同一棵树或池塘边观察十分钟。~记下鸟喙形状、体型和一个辨认度高的叫声，再对照本地鸟类图鉴。
drawing|sketching|sketch buildings|perspective drawing|素描|速写|画画~Draw a horizon line and a dot on it, then aim the receding edges of a street or table toward that dot.~Keep the vertical edges upright and let distant objects get smaller. A row of windows is a useful exercise.~Parallel edges receding from you appear to meet at a vanishing point, which gives a flat drawing depth.~先画一条视平线，在上面点一个消失点，把向远处延伸的街沿或桌边朝这个点画。~竖边保持竖直，再画一排逐渐变小的窗户，画面就有纵深了。
guitar|吉他~Tune the guitar and learn two open chords such as Em and Am. Pick each string once to check that it rings clearly.~Spend five minutes switching slowly between the two, then add a steady downstroke on each beat.~Clean chord changes at a slow tempo give your fingers a repeatable path.~先调弦，学Em和Am两个开放和弦，逐根拨弦听是否清楚。~每天花五分钟慢慢切换这两个指法，稳定后再加上每拍一次的向下扫弦。
photography|camera|taking photos|take better pictures|拍照|摄影~Pick a subject, move until the background is simple, then tap the subject to set focus on your phone.~Try the same shot from eye level and near the ground. For movement, start a burst a moment before the action peaks.~A small change in camera position can separate your subject from clutter more effectively than a filter.~先确定主体，移动几步避开杂乱背景，再在手机屏幕上点主体对焦。~分别从平视和贴近地面的位置拍一次。拍动作时提前一点开连拍。
origami|paper craft|just paper|折纸|纸艺~Fold a square of paper diagonally into a triangle and bring the two bottom corners up to the top.~Unfold those corners, fold the front top layer down, then tuck each side corner into the pocket to make a page marker.~A paper corner bookmark is a useful first project with only a few folds.~正方形纸沿对角线对折，把左右两角向上折到顶点。~展开两角，把顶点前面一层朝下折，再把两边的角塞进口袋，就成了书角书签。
balcony|herb garden|growing herbs|gardening|first garden|start a garden|small garden|阳台种菜|种香草|园艺~Try basil in a sunny spot or mint where you get some afternoon shade. Give mint its own pot.~Use a container with drainage holes and check the top layer of soil before watering.~Fresh herbs give you small regular harvests, even when there's only room for a couple of pots.~阳光足可以种罗勒，下午有些遮阴的地方可以种薄荷。薄荷单独用一个盆。~花盆底部要有排水孔，浇水前先摸摸表土。
chess|国际象棋~Before every move, check what your opponent just attacked. Picture your move and look for their strongest check or capture.~After a game, replay the first move where you lost material and find one way to defend the piece.~A short threat check catches loose pieces before you start planning a long combination.~每次落子前先看对方刚攻击了什么，再想象自己落子后，对方能怎样将军或吃子。~复盘时回到第一次白丢棋子的地方，找出一种保护它的办法。
journaling|diary|journal|日记|写手帐~Try three lines tonight. Write one thing you noticed, one thing that surprised you and one question you still have.~If you're stuck, describe the last sound you heard or sketch the view from your seat.~Concrete details give you a way into a day that otherwise feels uneventful.~今晚试着写三行，记下一件留意到的小事、一次意外和一个还在想的问题。~卡住时就从刚才听到的声音写起，或者画下眼前的景象。
hobby|hobbies|新爱好|兴趣爱好~Try a photo walk with a theme like reflections, a library cookbook challenge or a weekly sketch swap.~With a friend, each pick a color and spend twenty minutes finding it in unexpected places. Compare your favorite finds afterward.~A small shared challenge gives you something new to notice each time without buying supplies.~可以玩倒影主题街拍、借一本菜谱试做，或者每周互换一幅速写。~和朋友各选一种颜色，花二十分钟在街上找意外的配色，回来交换最喜欢的发现。
story writing|writing stories|creative writing|writing fiction|characters|小说创作|写故事~Give two characters different goals in the same scene. One needs to catch a train and the other wants them to stay.~Write the exchange without dialogue tags. Read it aloud and check if you can still tell who's speaking.~People with different goals notice different things and choose different words, which helps their voices stand apart.~让同一场戏里的两个人有不同目标，比如一个急着赶火车，另一个想留住他。~写一段对话，删掉人物名字再朗读，听听能否分清是谁在说话。
""")
cards("""
slow laptop|computer is slow|sluggish|speed up my laptop|电脑卡|电脑慢~When it slows down, open Activity Monitor on a Mac or Task Manager on Windows and sort apps by CPU and memory use.~Save your work and close the busiest unused app, then check whether performance improves.~A crowded browser or a background process can tie up memory even when you're working in another app.~电脑变慢时打开Mac活动监视器或Windows任务管理器，按CPU和内存占用排序。~保存工作后关掉占用高又暂时用不到的程序，观察速度变化。
organize photos|organize my photos|photos on my phone|整理照片|手机相册~Make albums for events you want to remember and use favorites for the few photos you'd actually print.~Start with just the last month. Before clearing duplicates, check that your originals are backed up somewhere independent.~Dates are already searchable on most phones, so albums are most useful for occasions and people.~按活动建相册，把值得冲印的照片加到收藏里。~先整理最近一个月，清理重复照片前确认原片已在另一处备份。
tablet|平板电脑~A tablet with a stylus is handy for handwritten notes, sketches and annotating slides. Choose a laptop for long papers or programming.~Check which apps your courses require and compare prices including the keyboard and pen.~The biggest difference for school is whether you work mostly by hand or need desktop software.~手写笔记、画图和批注课件适合平板，长篇写作和编程更适合笔记本。~先查课程要求的软件，比较价格时算上键盘和笔。
cloud storage|cloud computing|the cloud|云计算|云存储~Think of saving a picture on your phone and opening it later on your laptop.~Your phone sends a copy over the internet. The other device asks the service for that copy when you sign in.~The cloud is a collection of remote computers that store data or run software for you.~云服务用远程计算机替你存数据或运行程序。~手机把照片传到远程服务器，电脑登录同一账号后就能取回照片。
machine learning|artificial intelligence|机器学习|人工智能~Imagine showing a program thousands of emails labeled spam or regular mail.~The program adjusts how strongly it uses clues like repeated links, then predicts a label for a new email. You can check its accuracy on fresh examples.~Machine learning uses examples to discover patterns that help make predictions about new cases.~机器学习从例子中找出规律，再用这些规律判断新情况。~比如给程序看标过垃圾邮件和正常邮件的样本，程序学到各种线索的作用，再拿新邮件检验分类效果。
personal website|build a website|make a website|web development|个人网站|做网站~Start with a single page containing your name, one project you're proud of and a way to contact you.~Use HTML for the content and CSS for spacing and type. Open it on a phone before publishing it to a static host.~A single finished page is already useful and gives you a place to link future projects.~先做一个页面，放上名字、一件最喜欢的作品和联系方式。~用HTML写内容、CSS调整间距和字体，发布到静态托管平台前先在手机上看一遍。
notifications|screen time|digital detox|phone addiction|social media breaks|屏幕时间|手机通知~Silence promotional alerts and leave calls and messages from important contacts on.~Pick two times to check the other apps. Move them off the first screen so opening them takes a conscious choice.~A notification draws attention even if you decide to leave it unread.~关掉促销推送，保留重要联系人的消息和电话。~给其他应用安排两个固定查看时间，再把图标移出首屏。
language learning|new language|learning french|learning spanish|learning english|speaking practice|learn a language|外语|练口语|英语口语~Record a one-minute voice note about what you did today, then listen for a phrase you had to talk around.~Look up that phrase and record the same thought again. Once a week, try it with a language exchange partner.~Speaking makes gaps in your vocabulary obvious while the meaning you wanted is still fresh.~录一分钟语音讲今天做了什么，回听时找出一句说得很绕的地方。~查到更自然的表达后再录一次，周末找语伴用一遍。
vocabulary|new words|flashcards|memorize|remember what|背单词|记单词|记忆力~Put each new word into a short sentence about your own life. Cover the word and try to recall it from the sentence.~Review tomorrow, three days later and a week later. Bring back missed words sooner.~Trying to retrieve a word strengthens recall, and spacing the attempts checks what you really remember.~用新词写一句和自己生活有关的话，遮住单词，靠上下文回忆。~明天、三天后、一周后各测一次，忘掉的词提前复习。
procrastination|procrastinate|time management|homework off|putting things off|focus on|stay focused|拖延|专注|时间管理~Turn the task into something you can do in five minutes, like opening a document and writing three rough headings.~Set a timer, put your phone out of reach and leave yourself one precise next action when you stop.~Starting is easier when the first action has a visible finish line.~把任务缩到五分钟能做完的一步，比如打开文档，先写三个小标题。~开个计时器，把手机放远，停下时写清楚下次从哪一步接着做。
lecture notes|taking notes|note taking|课堂笔记|做笔记~Use the right side of the page for key ideas and examples. Put a question next to each idea in the left margin.~After class, cover your notes and answer the questions. Sum up the lecture from memory in two sentences.~Turning headings into questions makes a page of notes double as a practice test.~右边记重点和例子，左边空白处给每个重点配个问题。~课后盖住右边，试着回答左边的问题，再凭记忆用两句话概括这堂课。
study tips|studying|study habits|study for|new skill|learn faster|学习方法|学新技能|备考~Choose one tiny skill you can demonstrate in five minutes. Read one example, close it and try doing it yourself.~Check where you got stuck and repeat that part tomorrow with a different example.~Practicing from memory tells you which step still needs work.~挑一个五分钟就能演示的小技能，看完例子就合上资料自己做。~记下卡住的步骤，明天换个例子重做这一段。
read more|reading habit|阅读习惯|多看书~Keep a book where you usually reach for your phone and read two pages at the same point in your day.~Choose a short book you're curious about. If the first chapter feels like a chore, try a different one.~Pairing reading with an existing routine makes it easier to remember.~把书放在平时伸手拿手机的地方，每天固定一个时间先看两页。~挑一本真想读的短书，读完第一章还提不起劲就换一本。
presentation|public speaking|stage fright|演讲|上台紧张~Rehearse your opening twice out loud and organize the rest around three short cues on a card.~Practice once with a timer, pause after your first sentence and look at one friendly face as you speak.~Knowing how to start buys you time to settle into the rest of the talk.~把开场白大声练两次，后面只在卡片上写三个提示词。~计时彩排一遍，讲完第一句停一下，找一位神情友善的听众看着讲。
learn to code|learning to code|learn programming|coding project|learning python|学编程|学代码~Build a tiny quiz that asks one question, checks the answer and shows a score.~Start with Python's input and print. Put three questions in a list and loop through them, then test a wrong answer and a blank one.~A quiz exercises input, conditions and loops in a project you can finish in an afternoon.~做个小测验，先出一道题，检查答案并显示得分。~用Python的input和print起步，再把三道题放进列表循环提问，试试答错和留空时的效果。
""")
cards("""
make friends|making friends|meet new people|meet people|交朋友|认识新朋友~Choose a weekly activity where you'll see the same people, like a walking group, board game night or volunteer shift.~After a couple of visits, ask someone if they'd like to grab coffee on the way home.~Repeated contact makes it easy to pick up a conversation where you left off.~找一项每周都能遇到同一批人的活动，比如徒步、桌游或志愿服务。~熟悉几次后，问问聊得来的朋友结束后要不要一起喝杯咖啡。
keep in touch|keeping in touch|long distance friendship|stay in touch|保持联系~Send a photo from your day with a one-line note about why it reminded you of your friend.~Try a monthly catch-up at a time that works for both of you and trade short voice notes between calls.~Small updates give you something real to pick up on without waiting for big news.~拍一张今天的照片，配一句为什么看到它会想到对方。~约好每月聊一次，平时偶尔发条语音分享近况。
apologize|apologise|say sorry|道歉~Name what happened, acknowledge the inconvenience and offer a concrete way to make it right.~For a missed plan, try “I'm sorry I canceled so late. I know you'd set that time aside. Can I take care of planning the next one?”~A specific apology shows you understand what the other person had to deal with.~先说清做错了什么，再提具体补救办法。~临时爽约时可以说“抱歉这么晚才取消，我知道你特意留了时间。下次我来安排好吗？”
helping a friend move|help someone move|搬家~Offer to label boxes by room and pack a clearly marked first-night box with towels, chargers and basic kitchen supplies.~Bring tape and a marker. Ask which room to tackle so your friend can focus on the movers.~Having essentials together saves a long search through boxes at the end of the day.~帮忙按房间给纸箱贴标签，把毛巾、充电器和常用餐具放进一个醒目的箱子。~带上胶带和记号笔，先问朋友最希望你负责哪间房。
dinner party|host gift|做客|伴手礼~A small box of local sweets, a jar of jam or a handwritten note makes a thoughtful host gift.~If you want to bring a dish, ask first so it fits the meal. A gift for tomorrow's breakfast is easy on the host.~A gift the host can enjoy later leaves their carefully planned menu intact.~带盒当地小点心、一罐果酱或一张手写卡片都合适。~想带菜就提前问一声，带份第二天早餐能吃的礼物也很贴心。
small talk|starting conversations|start a conversation|conversation starter|break the ice|搭话|破冰~Start with something you have in common, like “How do you know the host?” or “Have you tried any of the food yet?”~Pick one detail from their answer to ask about and share a small related story of your own.~A shared setting gives both people something easy to talk about.~从眼前共同的经历聊起，比如“你和主人是怎么认识的？”~听对方回答后挑一个细节接着问，再说一件自己的相关小事。
chores|housework|roommate conflict|家务|分工~Pick a calm moment and describe one task that keeps falling to you. Ask if you can try a rota for a week.~For example, “I've been doing most of the dishes lately. Could we alternate evenings and check in on Sunday?”~A short trial makes it easier to agree on what feels fair.~找个轻松的时候，举一件总落到自己头上的家务，提议先轮流做一周。~可以说“最近碗大多是我洗的，咱们要不要隔天轮换，周日再看看合不合适？”
date idea|date night|low cost date|cheap date|约会~Try a bookstore treasure hunt. Each pick a book with a cover that reminds you of the other person and explain your choice over coffee.~For a free version, do the same thing with library books or public art on a walk.~A playful task gives you something to discover about each other.~试试书店寻宝，各挑一本封面让自己想到对方的书，喝咖啡时解释原因。~换成图书馆藏书或路边公共艺术也能免费玩。
small apartment|small space|cramped|小户型|空间小~Clear one walking path from the door to the window and move storage onto shelves above desk height.~Try a folding table or an ottoman with storage. Measure the space before buying anything.~A clear sight line and open floor space make a small room feel more generous.~先清出从门到窗的一条通道，把收纳往高处移。~试试折叠桌或带储物空间的坐凳，买之前先量好尺寸。
clutter|declutter|tidy|organize my desk|整理桌面|收纳~Clear one surface, then put back only what you used this week.~Give loose papers a single tray and choose a regular ten-minute slot to empty it.~A designated landing spot keeps small piles from spreading across the room.~先清空一个台面，只放回这周用过的东西。~零散纸张统一放进一个托盘，每周留十分钟把托盘清空。
environmentally friendly|eco friendly|disposable|plastic waste|sustainable living|reduce waste|环保|减塑~Leave a reusable shopping bag by your keys and take a refillable bottle when you go out.~Check your bin after a week. Pick the most common disposable item and look for a refill or reusable version.~Replacing something you throw away every day makes a bigger difference than changing a rare purchase.~购物袋放在钥匙旁，出门带上可重复装水的杯子。~一周后看看垃圾桶里最多的是什么，优先给这种一次性用品找替代品。
houseplants|indoor plants|室内植物|养花~Check the soil a couple of centimeters down before watering and make sure excess water can drain away.~Match the plant to your window light. For a forgiving first plant, try a spider plant in bright indirect light.~A fixed schedule can leave roots sitting in wet soil when a plant is growing slowly.~浇水前摸一下表土下两厘米，确认盆底能顺利排水。~按窗边光照选植物，明亮散射光下可以先试试吊兰。
volunteer|volunteering|help my community|志愿服务|志愿者~Ask your library about reading groups, a food bank about sorting shifts or a park group about cleanup days.~Try one shift before committing to a regular slot. Mention a skill you enjoy using and when you're free.~A trial shift lets you see how the work fits your schedule and where you're useful.~可以问图书馆的阅读活动、食物银行的分拣班次或公园清洁日。~先试一次，告诉负责人你喜欢做什么、哪些时段有空。
indoor activities|rainy day|rainy afternoon|wet afternoon|室内活动|下雨天~Turn the living room into a treasure hunt with picture clues hidden in books and under cushions.~Let the kids hide the next round. For a quieter option, make a tiny museum of favorite objects with handwritten labels.~Letting kids create their own clues keeps the game going after the first round.~用图画线索在客厅玩寻宝，把提示藏进书里或靠垫下。~第二轮让孩子藏线索。想安静一点就给喜欢的物件写说明牌，办个小博物馆。
outdoor activities|get outside|outdoors|户外活动~Try a neighborhood photo walk, a loop through a public garden or a picnic in a park you usually pass by.~Pick a theme like unusual doorways or bird calls and compare what you notice with a friend.~A theme makes a familiar route feel like a new place.~可以在街区散步拍照、逛植物园，或去常经过的公园野餐。~给散步定个主题，比如特别的门或鸟叫声，回来和朋友交换发现。
morning routine|mornings|leave on time|早起|早晨~Work backward from the time you need to leave. Set a reminder ten minutes before that for shoes, keys and a final check.~Pack your bag and lay out clothes the night before. Time the routine once to find the slowest step.~Taking a few decisions out of the morning leaves room for surprises.~从出门时间倒推，提前十分钟设提醒，穿鞋、拿钥匙、检查随身物品。~前一晚装好包、备好衣服，再实际计时一次看看哪步最费时间。
gift idea|birthday gift|handmade gift|生日礼物|手工礼物~Make a small envelope of memory cards, each with one moment you shared and a detail about why you remember it.~Add a card inviting them to repeat a favorite outing and put a date on it.~Specific memories make even a simple handmade gift feel personal.~用小信封装一叠回忆卡，每张写一件共同经历和一个印象深的细节。~最后一张写下次一起重温的约定和日期。
""")
cards("""
mystery novel|mystery book|detective fiction|mysteries|推理小说|侦探小说~Try Agatha Christie's The Murder of Roger Ackroyd for a compact village mystery with a narrator worth watching closely.~If you prefer wit and a larger cast, Richard Osman's The Thursday Murder Club follows four retirees investigating a local death.~A good mystery lets you form a theory and then gives you a reason to reconsider an earlier detail.~可以读阿加莎·克里斯蒂的《罗杰疑案》，是个小镇谜案，叙述者的措辞很值得留意。~喜欢幽默群像可以读理查德·奥斯曼的《星期四谋杀俱乐部》。
science fiction|sci fi|scifi|科幻小说~Try Ursula K. Le Guin's The Left Hand of Darkness for a story about trust, politics and how a visitor misreads an unfamiliar society.~For something shorter, Ted Chiang's Stories of Your Life and Others pairs big questions with intimate human choices.~Science fiction can change one rule of the world and follow what that does to ordinary relationships.~推荐勒古恩的《黑暗的左手》，讲一个外来者怎样误读陌生社会，又怎样学会信任。~想看短篇可以试试特德·姜的《你一生的故事》。
book recommendation|good book|books to read|recommend a book|推荐一本书|书单~For a thoughtful short novel, try The Little Prince by Antoine de Saint-Exupéry. For a warm family story, try Little Women by Louisa May Alcott.~If you'd prefer nonfiction, Mary Roach's Packing for Mars explores the everyday puzzles of living in space.~Short chapters are an easy way back into reading when you have a few minutes at a time.~想读短篇幅的作品可以选《小王子》，喜欢家庭故事可以读《小妇人》。~喜欢非虚构可以找玛丽·罗奇写太空生活的Packing for Mars。
jazz|爵士~Start with Miles Davis's Kind of Blue for spacious, unhurried playing. Then try Dave Brubeck's Time Out for playful rhythms.~On a second listen, follow the bass for a while and notice how the other players leave room for each other.~Jazz players often improvise over a shared structure, reacting to each other as they play.~可以从迈尔斯·戴维斯的Kind of Blue开始，再听戴夫·布鲁贝克的Time Out。~第二遍专心跟着低音声部，听乐手怎样即兴回应彼此。
impressionism|impressionist|印象派~Look for visible, broken brushstrokes, colored shadows and a sense of light changing from moment to moment.~Look at a Monet painting up close, then step back and see how separate touches of color merge into water or sky.~The Impressionists often tried to capture a fleeting experience of light rather than sharply outline every object.~留意短促可见的笔触、带颜色的阴影和瞬间变化的光。~近看一幅莫奈，再退几步，观察分散的色点如何汇成水面和天空。
silent movie|silent film|默片~Try Buster Keaton's Sherlock Jr. for a playful mix of movie magic and physical comedy.~Charlie Chaplin's City Lights is a lovely second choice if you want a more tender story.~In a silent film, posture, framing and timing carry much of the dialogue's usual work.~可以先看巴斯特·基顿的《福尔摩斯二世》，里面有不少巧妙的身体喜剧。~想看温柔一点的故事可以接着看卓别林的《城市之光》。
book club|读书会~Choose a short book you can borrow easily and agree on a date and a stopping point.~Open with “Which scene stayed with you?” Then invite everyone to bring one question and let a different person choose the next book.~Starting with a scene lets everyone contribute without needing a polished interpretation.~先选一本容易借到的短书，约好日期和读到哪一章。~用“哪一幕让你印象最深”开场，每人带一个问题，下次换个人选书。
game night|board games|board game|桌游~Try Just One, a cooperative guessing game where duplicate clues disappear. For a quiet two-player option, try the cooperative card game The Fox in the Forest Duet.~For a mixed group, start with a practice round and rotate partners so newcomers meet someone right away.~A shared puzzle gives strangers something concrete to talk about without putting one person on the spot.~可以玩合作猜词桌游Just One，重复线索会被消掉。两人可以试试合作纸牌The Fox in the Forest Duet。~先玩一轮练习局，再换搭档，让新朋友自然认识彼此。
""")

# Terms, central explanation, example or observation, Chinese explanation.
SCIENCE = """
photosynthesis|make their own food|光合作用~Plants use light energy to turn carbon dioxide and water into sugars, releasing oxygen.~The carbon in the air becomes part of the sugar, which the plant can use to build new leaves and stems.~植物用光能把二氧化碳和水转化成糖，并释放氧气。空气中的碳由此进入植物体，用来长出新叶和茎。
food chain|food web|ecosystem|食物链|生态系统~An ecosystem includes living things and their surroundings. A food chain traces how energy moves between organisms.~Draw grass → grasshopper → frog → heron. Each arrow points from the food toward the animal that eats it.~生态系统包括生物和周围环境。画一条草→蚱蜢→青蛙→苍鹭的食物链，箭头从食物指向吃它的动物，表示能量传递方向。
seasons|earth tilt|earth's tilt|四季|季节变化~Earth's axis is tilted as it orbits the Sun. A hemisphere tilted toward the Sun gets longer days and more direct light, giving it summer.~Six months later the same hemisphere tilts away and has winter. That is why Australia and Canada have opposite seasons.~地轴倾斜，地球公转时，朝向太阳的半球白天更长、日照更直接，进入夏季。半年后情况反过来，所以南北半球季节相反。
clouds|cloud formation|云朵|云怎么~Rising moist air cools, and water vapor condenses into tiny droplets or forms ice crystals.~Each droplet falls very slowly. Even gentle upward air currents can keep it aloft while more moist air feeds a growing cloud.~潮湿空气上升冷却，水汽凝结成小水滴或形成冰晶。小水滴下落很慢，微弱上升气流就能托住它们，持续补充的水汽让云越来越大。
gravity|free fall|falling objects|重力|引力|自由落体~Gravity pulls masses toward one another. Near Earth, a heavier object feels a stronger pull but also has proportionally more inertia.~With air resistance removed, a feather and a hammer dropped together accelerate at the same rate and land together.~物体之间相互吸引。靠近地面时，质量越大的物体受到的重力越大，惯性也同比增加。排除空气阻力，羽毛和锤子会一起落地。
rainbow|彩虹~Sunlight bends as it enters a raindrop, reflects inside and bends again as it leaves. Different colors bend by different amounts.~With the Sun behind you and rain ahead, many drops send different colors toward your eyes in an arc.~阳光进入雨滴时折射，在内部反射，离开时再次折射。不同颜色偏折程度不同，背对太阳看向雨幕，就有机会看到彩色圆弧。
adaptation|adaptations|desert animals|沙漠动物|生物适应~An adaptation is an inherited feature or behavior that helps an organism survive and reproduce in its environment.~Large ears help a desert fox release heat, and being active at night helps it avoid the hottest hours.~生物的适应性特征有助于在环境中生存繁殖。比如耳廓狐的大耳朵帮助散热，夜间活动也能避开白天的酷热。
electricity|electrical circuit|light switch|电路|电流~An electric current is a flow of charge. In a simple circuit, the current needs a complete path through the power source and bulb.~Opening the switch breaks that path. Closing it restores the path and the bulb lights up.~电流是电荷的定向移动。简单电路里，电源和灯泡要连成闭合回路。开关断开时电流停止，闭合时灯又亮起来。
thunder|lightning|雷声|闪电~Lightning heats the air so rapidly that it expands and creates a sound wave. That sound is thunder.~Light travels much faster than sound, so you see the flash before the sound reaches you.~闪电让空气迅速升温膨胀，产生的声波就是雷声。光比声音传播得快，所以会先看到闪电再听到雷声。
erosion|侵蚀~Erosion moves rock and soil from one place to another. A river carries sand and pebbles that gradually scrape its bed and banks.~Over many years the channel can deepen into a valley. On bends, faster water often cuts into the outside bank.~河流携带泥沙和石子，不断磨蚀河床和河岸。年复一年，河道逐渐加深，形成河谷，弯道外侧常常侵蚀更强。
equivalent fractions|fractions|分数相等|等值分数~A fraction describes part of a whole. Multiplying the top and bottom by the same nonzero number changes how finely you divide it while keeping the amount the same.~Shade half a rectangle, then divide both halves in two. Two of the four pieces are shaded, so 1/2 equals 2/4.~分数表示整体的一部分。分子、分母同乘一个非零数，分得更细，总量相同。长方形先涂一半，再把每半分成两份，涂色部分就是四分之二。
shadow|shadows|影子~A shadow forms where an object blocks light. The lower the Sun sits in the sky, the farther a shadow stretches along the ground.~Mark the end of a post's shadow in the morning and near solar noon. The second mark is usually much closer to the post.~物体挡住光就形成影子。太阳越低，影子在地面上伸得越远。早晨和正午各标一次杆子影子的末端，正午的标记通常离杆子更近。
tectonic plates|plate tectonics|earth's crust|crust of the earth|earthquakes|板块运动|地壳运动~Earth's rigid outer shell is broken into plates that move slowly over hotter rock below. Over long periods, that rock can flow under pressure.~A plate moving just a few centimeters each year can travel many kilometers in a million years.~地球坚硬的外壳分为多个板块。下面较热的岩石在长期受力下会缓慢流动。板块每年移动几厘米，百万年就能走出几十公里。
water cycle|水循环~Sunlight evaporates water from oceans and rivers. The vapor rises, cools and forms droplets in clouds.~Rain or snow returns water to land, where it can soak into the ground or flow back to the sea.~阳光使海洋和河流中的水蒸发，水汽上升遇冷形成云，再以雨雪回到地面，渗入地下或流回大海。
solar system|太阳系~The Sun's gravity holds the planets and many smaller objects in orbit.~Moving outward from the Sun, the eight planets are Mercury, Venus, Earth, Mars, Jupiter, Saturn, Uranus and Neptune.~太阳的引力让行星和许多小天体沿轨道运行。八大行星从里到外依次是水星、金星、地球、火星、木星、土星、天王星和海王星。
magnetism|magnets|磁铁|磁性~A magnet creates a magnetic field around it. Opposite poles attract and like poles repel.~Bring two bar magnets close, then turn one around. You can feel the force change direction.~磁铁周围有磁场，同极相斥，异极相吸。把两块条形磁铁靠近，再将其中一块调头，就能感到力的方向发生变化。
solar energy|solar panels|太阳能~Sunlight gives electrons in a solar cell enough energy to move. The cell's internal electric field separates charges and helps drive a current through a connected circuit.~An inverter can turn the panels' direct current into alternating current used by household appliances.~光照使太阳能电池中的电子获得能量，内部电场分离电荷，在外接电路中产生电流。逆变器能把直流电转成家用交流电。
pollination|授粉~Pollination moves pollen from a flower's anther to a stigma, making fertilization possible.~A bee can pick up pollen on its body while collecting nectar and brush some onto the next flower.~授粉是花粉从花药转移到柱头的过程，为受精创造条件。蜜蜂采蜜时身上沾的花粉可以带到下一朵花。
blue sky|sky blue|sky is blue|天空为什么是蓝|天空是蓝~Air molecules scatter shorter wavelengths of sunlight more strongly than longer ones. That sends blue light toward us from all over the sky.~At sunset, sunlight takes a longer path through the air. More blue scatters out of the direct beam, leaving reds and oranges.~空气分子对短波光的散射更强，蓝光从天空各处进入眼睛。日落时阳光穿过更长的大气路径，直射光中剩下较多红光和橙光。
""".strip().splitlines()

PLACES = """
kyoto|京都~the Philosopher's Path early in the morning~the small lanes around Nanzen-ji~a sketch of a canal bridge~清早沿哲学之道散步，再逛南禅寺附近的小巷，找座小桥画张速写。
madrid|马德里~the Prado for Velázquez and Goya~a walk through Retiro Park~the Reina Sofía for modern art~上午去普拉多美术馆看委拉斯开兹和戈雅，接着去丽池公园走走，喜欢现代艺术可以再去索菲娅王后艺术中心。
paris|巴黎~the Musée d'Orsay for Impressionist paintings~a stroll along the Seine~a picnic in the Luxembourg Gardens~先去奥赛博物馆看印象派，再沿塞纳河散步，下午到卢森堡公园野餐。
london|伦敦~the South Bank on foot~Tate Modern~a walk across the Millennium Bridge toward St Paul's~从泰晤士河南岸步行到泰特现代美术馆，再过千禧桥去圣保罗大教堂。
tokyo|东京~Asakusa and the lanes around Sensō-ji~a riverside walk by the Sumida~the museums in Ueno Park~先逛浅草寺周边的小巷，再沿隅田川散步，下午去上野公园看展。
rome|罗马~the Pantheon early in the day~Piazza Navona~a sunset walk across the Tiber into Trastevere~清早看万神殿，再逛纳沃纳广场，日落前过台伯河去特拉斯提弗列。
new york city|nyc|纽约~the High Line~Chelsea Market for lunch~a walk along the Hudson~沿高线公园散步，中午去切尔西市场，下午沿哈德逊河走走。
lisbon|里斯本~the lanes of Alfama~the views from Portas do Sol~a riverside walk from Praça do Comércio~逛阿尔法玛老街，到太阳门观景台看屋顶和河面，再从商业广场沿河散步。
barcelona|巴塞罗那~the Sagrada Família~a walk down Passeig de Gràcia~the lanes of the Gothic Quarter~上午看圣家堂，再沿格拉西亚大道散步，傍晚逛哥特区。
""".strip().splitlines()


def _flat(t):
    return re.sub(r"[^a-z0-9'一-鿿]+", " ", t.lower().replace("’", "'")).strip()


@lru_cache(maxsize=2048)
def _compile(terms):
    english = []
    zh = []
    for term in terms.split("|"):
        (zh if re.search(r"[一-鿿]", term) else english).append(term)
    choices = []
    if english:
        choices.append(
            r"\b(?:"
            + "|".join(map(re.escape, sorted(english, key=len, reverse=True)))
            + r")\b"
        )
    if zh:
        choices.extend(zh)
    return re.compile("|".join(choices))


def _pick(table, s):
    hits = []
    for words, row in table:
        m = _compile(words).search(s)
        if m:
            hits.append(((len(m[0].split()), len(m[0]), m.start()), row))
    return max(hits, key=lambda v: v[0])[1] if hits else None


def _fields(data):
    pairs = []
    for row in data:
        terms, *pieces = row.split("~")
        pairs.append((terms, pieces))
    return pairs


_CLASSES = _fields(SCIENCE)
_CITIES = _fields(PLACES)
_COACH = [(item.terms, item) for item in TOPICS]


def _has(s, terms):
    return _compile(terms).search(s) is not None


def reply(t: str) -> str | None:
    """Provide an answer only for a supported topic and request type."""
    if not isinstance(t, str) or not 3 <= len(t) <= 430:
        return None
    if re.search(r"```|https?://|[{}]|(?:\d+\s*[+*/=]\s*\d+)", t):
        return None
    zh = bool(re.search("[一-鿿]", t))
    s = _flat(t)
    if _has(
        s,
        "translate|summarize|rewrite|rephrase|extract|json|csv|python function|sql|write a poem|write a story|draft an email|write an email|write a letter|my name is|sort these|calculate|capital of|current price|weather forecast|open today|翻译|总结这|改写|润色|提取|写一首|写一封|写一篇|写个函数|首都是|天气预报|多少钱",
    ):
        return None
    if re.search(
        r"\b(?:how many|how much|what time|how long|where is|when was|who (?:invented|wrote|created|is)|what year)\b|多久|多少|几点|是谁|哪一年",
        s,
    ):
        return None
    if not (
        zh
        or "?" in t
        or _has(
            s,
            "i|i'm|i'd|i've|give me|tell me|suggest|recommend|tips|explain|what|why|how|help me|ideas|my",
        )
    ):
        return None
    explanation = _has(
        s,
        "why|how does|how do they|how do we|how it works|how they work|what is|what's|what are|explain|understand|curious|benefits|advantages|why should|why is|what makes|为什么|原因|原理|解释|是什么|好处",
    )
    brief = _has(
        s,
        "briefly|brief|quick tip|one tip|one idea|one sentence|short answer|简单说|一句话|简短|简要",
    )
    learn = _has(
        s,
        "learn|learning|starting|practice|first time|beginner|start|started|new to|自己学|初学|新手|入门",
    )
    science = _pick(_CLASSES, s)
    if science and not _has(
        s,
        "tips for|travel|photography|take photos|design a|make a model|experiment|搭配|拍照|怎么做模型",
    ):
        core, example, cn = science
        if zh:
            return cn.split("。")[0] + "。" if brief else cn
        return core if brief else core + " " + example
    city = _pick(_CITIES, s)
    if (
        city
        and _has(
            s,
            "trip|visit|heading|planning|travel|things to do|afternoon|morning|weekend|recommend|places|sights|must see|sightseeing|city|旅游|玩|旅行|逛|景点|一日游|散步",
        )
        and not _has(
            s,
            "airport|hotel|restaurant|currency|train schedule|visa|flight|餐馆|酒店|签证",
        )
    ):
        first, second, third, cn = city
        if zh:
            return cn
        if brief:
            return f"I'd start with {first}."
        return f"I'd start with {first}, then make time for {second}. If you have room in the day, add {third}."
    card = _pick(_COACH, s)
    if card is None:
        return None
    if _has(
        s,
        "birdwatching|balcony|food waste|picnic|brunch|paper craft|travel journal|game night|game nights|book club|solo trip|street photography|dinner party|chess|vocabulary|hobbies|volunteering|birthday gift|notifications|phone addiction",
    ):
        # An explicit use case can be more specific than a longer background noun.
        subset = [
            (terms, c)
            for terms, c in _COACH
            if terms.split("|")[0]
            in {
                "birdwatching",
                "balcony",
                "food waste",
                "picnic",
                "brunch",
                "origami",
                "travel journal",
                "game night",
                "book club",
                "solo trip",
                "photography",
                "dinner party",
                "chess",
                "vocabulary",
                "hobby",
                "volunteer",
                "gift idea",
                "notifications",
            }
        ]
        card = _pick(subset, s) or card
    topic = card.terms.split("|")[0]
    if topic == "dinner party" and not _has(s, "guest|bring|invited|gift|做客|带什么"):
        return None
    if topic == "vegetable" and not _has(
        s, "cook|kitchen|food|make|meal|dinner|recipe|eat|do with|炒菜|做菜|晚饭|吃什么"
    ):
        return None
    if topic == "coffee" and not _has(
        s, "bitter|sour|brewing|brew|taste|better|make|发苦|冲|酸|味道"
    ):
        return None
    if topic == "tablet" and not _has(
        s, "laptop|school|course|study|class|college|student|笔记本|上学|学生|大学"
    ):
        return None
    if (
        topic == "guitar"
        and not learn
        and not _has(s, "tips|advice|improve|better|练习|怎么学")
    ):
        return None
    if topic == "story writing" and not _has(
        s, "novel|writing|story|stories|book|fiction|故事|小说"
    ):
        return None
    if topic == "chess" and not _has(
        s,
        "improve|strategy|better|tips|help|new|beginner|learning|practice|lost|losing|attack|技巧|进步|提高|初学",
    ):
        return None
    # Plug a requested practice language into the exercise and adjust resources
    # for the available equipment. These details are optional.
    if topic == "language learning":
        lang = re.search(
            r"\b(spanish|french|english|german|italian|portuguese|japanese|korean|mandarin|arabic)\b",
            s,
        )
        if lang and not zh:
            first = card.step.replace("voice note", "voice note in " + lang[1].title())
            return first if brief else first + " " + card.detail
    if topic == "photography" and not zh and not _has(s, "phone|smartphone|iphone"):
        first = card.step.replace(
            "tap the subject to set focus on your phone", "focus on the subject"
        )
        return first if brief else first + " " + card.detail
    if (
        topic == "game night"
        and not zh
        and _has(s, "two people|couple|two players|two player|2 players")
    ):
        return "The Fox in the Forest Duet is a cooperative card game for two. You work together to collect gems while keeping your token on the forest path."
    if zh:
        return card.zh if brief else card.zh + card.more
    if (
        _has(
            s,
            "recommend|suggest|suggestions|ideas|try|advice|tips|help|where should|any good|what are some|what's a good|what's an easy|what's a nice|how can|how should|how do i|what could i|what should i|what can i",
        )
        or learn
    ):
        explanation = False
    if topic in {"cloud storage", "machine learning"}:
        explanation = True
    if explanation:
        return (
            card.reason
            if brief
            else card.reason
            + " "
            + (
                card.detail
                if topic in {"machine learning", "impressionism"}
                else card.step
            )
        )
    if brief:
        return card.step
    if _has(s, "why it works|and why|explain why"):
        return card.step + " " + card.reason
    return card.step + " " + card.detail

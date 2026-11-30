import random

import aiohttp
import commands.github as github
import commands.huaji as huaji

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, register

quotes = [
    "滑稽是人类进步的阶梯。",
    "滑而不稽则罔，稽而不滑则殆。",
    "真是滑天下之大稽。",
    "稽稽稽墨稽墨，稽稽墨稽墨稽~",
    "武装直升稽！！",
    "恐怖稽器人！！",
    "读万卷书，不如滑万里稽。",
]


@register(
    "astrbot_plugin_meower", "HuajiSoup", "AstrBot Meower 插件，纯粹用来测试。", "0.0.3"
)
class MyPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig | None = None):
        super().__init__(context)
        self.config = config

    async def initialize(self):
        """可选择实现异步的插件初始化方法，当实例化该插件类之后会自动调用该方法。"""

    @filter.command_group("huaji", alias={"滑稽"})
    def huaji_group(self):
        """huaji组命令"""
        pass

    @huaji_group.command("random", alias={"rand", "随机数"})
    async def huaji_random_int(self, event: AstrMessageEvent, max_value: int = 100):
        """随机整数，可指定上限。"""
        rand_int = random.randint(1, max_value)
        yield event.plain_result(f"{rand_int}")

    @huaji_group.command("meow", alias={"喵"})
    async def huaji_meow(self, event: AstrMessageEvent):
        """喵~"""
        yield event.plain_result("喵~")

    @huaji_group.group("quote", alias={"名言", "名言警句"})
    def huaji_quote_group(self):
        """名言警句组命令"""
        pass

    @huaji_quote_group.command("add", alias={"添加"})
    async def huaji_quote_add(self, event: AstrMessageEvent, new_quote: str):
        """添加新名言"""
        if "稽" not in new_quote:
            yield event.plain_result("不是滑稽的名言不加哦喵")
            return
        stored_quotes = await self.get_kv_data("quotes", quotes)
        if stored_quotes is None:
            stored_quotes = list(quotes)
        stored_quotes.append(new_quote)
        await self.put_kv_data("quotes", stored_quotes)
        yield event.plain_result(f"滑稽水怪记住了喵，{new_quote}")

    @huaji_quote_group.command("say", alias={"说"})
    async def huaji_quote_random(self, event: AstrMessageEvent):
        """输出随机名言"""
        stored_quotes = await self.get_kv_data("quotes", quotes)
        if stored_quotes is None or len(stored_quotes) == 0:
            stored_quotes = list(quotes)
        yield event.plain_result(random.choice(stored_quotes))

    @huaji_quote_group.command("clear", alias={"remove", "清除"})
    async def huaji_quote_clear(self, event: AstrMessageEvent):
        """清除所有名言"""
        await self.put_kv_data("quotes", [])
        yield event.plain_result("滑稽水怪把添加的名言都忘了喵")

    @huaji_group.command("image", alias={"pic", "搜图", "图片"})
    async def huaji_image(
        self,
        event: AstrMessageEvent,
        keyword: str = "香蕉",
    ):
        """搜索关键词图片"""

        try:
            result = await huaji.search_image(keyword)
            if result:
                event.image_result(result)
                event.plain_result(
                    f"滑稽水怪找到{keyword}的图片了喵~\n链接在这里：{result}"
                )
                return
            event.plain_result(f"555，滑稽水怪没找到{keyword}的图片喵。。")

        except aiohttp.ClientError as e:
            logger.error(f"网络请求出现异常，报错信息如下：{e}")
            yield event.plain_result("555，滑稽水怪断网了喵")
        except Exception as e:
            logger.error(f"插件运行出现异常，报错信息如下：{e}")
            yield event.plain_result("555，滑稽水怪被玩坏了喵")

    @filter.command("check", alias={"检查仓库"})
    async def check_github(self, event: AstrMessageEvent):
        """检查所有已配置 GitHub 仓库的最新提交与总提交数。"""
        if self.config is None:
            yield event.plain_result("滑稽水怪还没有配置文件喵，无法检查仓库")
            return

        repos = self.config.get("github_repos", []) or []
        if not repos:
            yield event.plain_result(
                "还没有配置任何要 check 的仓库喵，去插件设置里添加一下吧～"
            )
            return

        token = self.config.get("github_token", "") or ""
        result = await github.check_repositories(repos, token)
        yield event.plain_result(result)

    # @filter.command("helloworld")
    # async def helloworld(self, event: AstrMessageEvent):
    #     """repeat your msg""" # 这是 handler 的描述，将会被解析方便用户了解插件内容。建议填写。
    #     user_name = event.get_sender_name()
    #     message_str = event.message_str # 用户发的纯文本消息字符串
    #     message_chain = event.get_messages() # 用户所发的消息的消息链 # from astrbot.api.message_components import *
    #     logger.info(message_chain)
    #     yield event.plain_result(f"Hello, {user_name}, 你发了 {message_str}!") # 发送一条纯文本消息

    async def terminate(self):
        """可选择实现异步的插件销毁方法，当插件被卸载/停用时会调用。"""

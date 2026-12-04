import random
import re
from pathlib import Path

import aiohttp

from astrbot.api import AstrBotConfig, logger, message_components as msg_comp
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.message_components import Image, Reply
from astrbot.api.star import Context, Star, StarTools, register

from .commands import github, huaji, images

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
    image_data_dir: Path

    def __init__(self, context: Context, config: AstrBotConfig | None = None):
        super().__init__(context)
        self.config = config

    async def initialize(self):
        """可选择实现异步的插件初始化方法，当实例化该插件类之后会自动调用该方法。"""
        self.image_data_dir = StarTools.get_data_dir()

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

    @filter.event_message_type(filter.EventMessageType.ALL)
    @filter.custom_filter(images.ImageLibraryFilter)
    async def handle_image_library(self, event: AstrMessageEvent):
        """Save named message images or recall an image by its name."""
        message = event.get_messages()
        message_text = event.get_message_str() or ""

        save_match = re.search(r"^\s*这是\s*(.+?)\s*$", message_text)
        save_label = save_match.group(1).strip(" \t\r\n") if save_match else ""
        event.stop_event()

        if save_match:
            selected_images = [
                component for component in message if isinstance(component, Image)
            ]
            for component in message:
                if isinstance(component, Reply):
                    selected_images.extend(
                        image
                        for image in component.chain or []
                        if isinstance(image, Image)
                    )

            if len(selected_images) >= 9:
                selected_images = selected_images[0:9]
            if save_label and selected_images:
                saved_count = await images.save_images(
                    self.image_data_dir,
                    save_label,
                    selected_images,
                )
                if saved_count:
                    yield event.plain_result(
                        f"这{'张' if saved_count == 1 else '些'}图是{save_label} ✍️✍️✍️"
                    )
                else:
                    yield event.plain_result("没看到图喵~")
                return
            if save_label:
                yield event.plain_result("没看到图喵")
                return
            yield event.plain_result("！？滚木？！")
            return

        send_match = re.search(r"^\s*发\s*(.+?)\s*$", message_text)
        requested_label = send_match.group(1).strip(" \t\r\n") if send_match else ""

        if not requested_label:
            return

        matched_image = images.next_image(self.image_data_dir, requested_label)
        event.stop_event()
        if matched_image is None:
            yield event.plain_result(f"好像被玩坏了喵~")
            return
        if not matched_image[0]:
            yield event.chain_result([
                msg_comp.Plain(f"没找到{requested_label}喵，随便发一张吧喵"),
                msg_comp.Image.fromFileSystem(matched_image[1])
            ])
        yield event.image_result(str(matched_image[1]))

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

from typing import Annotated, ClassVar, TypedDict

from crawlee import Request
from crawlee.crawlers import (
    AbstractHttpCrawler,
    BeautifulSoupCrawler,
    BeautifulSoupCrawlingContext,
    ParsedHttpCrawlingContext,
)
from crawlee.http_clients import CurlImpersonateHttpClient
from crawlee.storage_clients import RedisStorageClient
from crawlee.storages import RequestQueue

from frontier.settings import settings


class CzechNationalBankCrawler[CrawlerContext: ParsedHttpCrawlingContext]:
    LABEL = "czech national bank"
    CNB_AJAX_TPL_URL: ClassVar[str] = (
        "https://www.cnb.cz/system/modules/org.opencms.apollo/elements/list-ajax.jsp?contentpath=/cs/.content/lists/l_00008.xml&page={page}"
    )

    class State(TypedDict):
        page: Annotated[int, ">=1, 1 is initial value (main page)"]

    @classmethod
    async def instrument[Crawler: AbstractHttpCrawler](cls, crawler: Crawler) -> None:
        crawler.router.handler(cls.LABEL)(
            cls.handler,
        )

        await crawler.add_requests(
            [
                Request.from_url(
                    CzechNationalBankCrawler.news_page(1),
                    label=cls.LABEL,
                )
            ],
        )

    @classmethod
    def news_page(cls, page: int, /) -> str:
        return cls.CNB_AJAX_TPL_URL.format(page=page)

    @staticmethod
    async def handler(context: BeautifulSoupCrawlingContext) -> None:
        context.log.info(f"Processing {context.request.url}")
        state: CzechNationalBankCrawler.State = await context.use_state({"page": 1})
        # enqueue articles
        await context.enqueue_links(
            selector=".teaser-head",
            label=CzechNationalBankCrawler.LABEL,
        )
        if len(await context.extract_links(selector=".teaser-head")):
            state["page"] += 1
            await context.enqueue_links(
                requests=[
                    Request.from_url(
                        CzechNationalBankCrawler.news_page(state["page"]),
                        label=CzechNationalBankCrawler.LABEL,
                    ),
                ],
            )


async def main() -> None:
    opts = {}
    if settings.redis.dsn is not None:
        opts |= {
            "client": await RedisStorageClient(
                connection_string=settings.redis.dsn
            ).create_rq_client(),
            "id": "redis-crawler",
            "name": "local",
        }
    if opts:
        rq = RequestQueue(**opts)
    else:
        rq = await RequestQueue.open()
    crawler = BeautifulSoupCrawler(
        http_client=CurlImpersonateHttpClient(),
        request_manager=rq,
    )

    await CzechNationalBankCrawler.instrument(crawler)

    await crawler.run()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())

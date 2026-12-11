import os
import sys

import bootstrap


def main():
    bootstrap.force_utf8_stdout()
    bootstrap.ensure_dependencies()

    if not bootstrap.server_alive():
        sys.exit(
            "Сервер со статьями не запущен.\n"
            "Откройте второй терминал в папке лабы и выполните:\n"
            "    python3 localwiki.py\n"
            "Оставьте его работать и запустите main.py снова."
        )

    from scrapy.crawler import CrawlerProcess

    from wiki_crawler import WikiCrawler

    start = os.environ.get("WIKI_START")
    if start:
        WikiCrawler.start_urls = [start]

    process = CrawlerProcess({
        "USER_AGENT": "lab/1.0",
        "LOG_LEVEL": "ERROR",
        "CONCURRENT_REQUESTS": 8,
    })
    process.crawl(WikiCrawler)
    process.start()


if __name__ == "__main__":
    main()

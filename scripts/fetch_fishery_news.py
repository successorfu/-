#!/usr/bin/env python3
"""抓取官方栏目标题与链接；失败时保留上次数据。仅依赖 Python 标准库。"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlparse

SOURCE = 'https://yyj.moa.gov.cn/gzdt/'
OUTPUT = Path(__file__).resolve().parents[1] / 'services/industry-news.js'

class NewsParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = {}
        self.current = None
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'a':
            url = urljoin(SOURCE, attrs.get('href', ''))
            self.current = None
            if urlparse(url).hostname == 'yyj.moa.gov.cn' and re.search(r'/t\d{8}_\d+\.htm$', url):
                self.current = {'url': url, 'title': attrs.get('title', ''), 'text': ''}
    def handle_data(self, data):
        if self.current is not None:
            self.current['text'] += data
    def handle_endtag(self, tag):
        if tag != 'a' or self.current is None:
            return
        item, self.current = self.current, None
        date = re.search(r'\d{4}-\d{2}-\d{2}', item['text'])
        if not date or not item['title'].strip():
            return
        published = date.group()
        datetime.strptime(published, '%Y-%m-%d')
        self.items[item['url']] = dict(id=hashlib.sha256(item['url'].encode()).hexdigest()[:16], title=item['title'].strip(), publishedAt=published, source='农业农村部渔业渔政管理局', url=item['url'])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--html', type=Path, help='从已下载的官方栏目 HTML 导入，用于离线复现')
    parser.add_argument('--limit', type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.limit <= 100:
        parser.error('--limit 必须在 1–100 之间')
    if args.html:
        html = args.html.read_text(encoding='utf-8')
    else:
        request = Request(SOURCE, headers={'User-Agent': 'FisheryNewsCollector/1.0'})
        with urlopen(request, timeout=30) as response:
            html = response.read().decode('utf-8')
    collector = NewsParser()
    collector.feed(html)
    items = sorted(collector.items.values(), key=lambda x: x['publishedAt'], reverse=True)[:args.limit]
    if not items:
        raise RuntimeError('未解析到资讯，保留原数据；请检查官网结构')
    payload = dict(updatedAt=datetime.now(timezone.utc).isoformat(), sourceUrl=SOURCE, items=items)
    temporary = OUTPUT.with_suffix('.tmp')
    temporary.write_text('// 由 scripts/fetch_fishery_news.py 生成，请勿手改\nmodule.exports = ' + json.dumps(payload, ensure_ascii=False, indent=2) + ';\n', encoding='utf-8')
    temporary.replace(OUTPUT)
    print(f'已保存 {len(items)} 条资讯：{OUTPUT}')

if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(f'抓取失败：{error}', file=sys.stderr)
        sys.exit(1)

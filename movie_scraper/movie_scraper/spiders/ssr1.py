import scrapy
import re
from urllib.parse import urljoin



class Ssr1Spider(scrapy.Spider):
    name = 'ssr1'
    allowed_domains = ['ssr1.scrape.center']

    def __init__(self, max_pages=None, *args, **kwargs):
        super(Ssr1Spider, self).__init__(*args, **kwargs)
        self.max_pages = int(max_pages) if max_pages else 11

    def start_requests(self):
        for page in range(1, self.max_pages + 1):
            if page == 1:
                url = 'https://ssr1.scrape.center/'
            else:
                url = f'https://ssr1.scrape.center/page/{page}'
            yield scrapy.Request(url, callback=self.parse_list)

    def parse_list(self, response):
        """解析列表页，提取电影链接"""
        movie_links = response.css('.el-card .name::attr(href)').getall()
        self.logger.info(f"第{response.url}页找到 {len(movie_links)} 个电影链接")

        for link in movie_links:
            movie_url = urljoin('https://ssr1.scrape.center', link)
            yield scrapy.Request(movie_url, callback=self.parse_movie_detail)

    def parse_movie_detail(self, response):
        """解析电影详情页 - 根据实际网站结构"""
        self.logger.info(f"解析电影详情页: {response.url}")

        # 电影名称
        full_name = response.css('h2.m-b-sm::text').get(default='').strip()
        name_parts = full_name.split(' - ', 1)
        movie_name_zh = name_parts[0] if len(name_parts) > 0 else ''
        movie_name_en = name_parts[1] if len(name_parts) > 1 else ''

        # 评分
        rating_text = response.css('p.score::text').get(default='').strip()
        rating = float(rating_text) if rating_text else None

        # 分类
        categories = response.css('.categories button span::text').getall()
        categories = [cat.strip() for cat in categories if cat.strip()]

        # 提取所有info div的内容
        info_divs = response.css('div.info')

        # 初始化变量
        region = None
        duration = None
        release_date_str = None
        director = None  # 可能没有导演信息

        # 解析第一个info div：包含地区和时长
        if len(info_divs) > 0:
            first_info = info_divs[0].xpath('string()').get(default='').strip()
            self.logger.info(f"第一个info div: {first_info}")

            # 格式可能是：中国内地、中国香港 / 171 分钟
            if '/' in first_info:
                parts = first_info.split('/')
                if len(parts) >= 2:
                    # 第一部分是地区
                    region = parts[0].strip()

                    # 第二部分是时长，提取数字
                    duration_text = parts[1].strip()
                    match = re.search(r'(\d+)\s*分钟', duration_text)
                    if match:
                        try:
                            duration = int(match.group(1))
                        except ValueError:
                            duration = None
                    else:
                        # 如果没有"分钟"，尝试直接提取数字
                        match = re.search(r'(\d+)', duration_text)
                        if match:
                            try:
                                duration = int(match.group(1))
                            except ValueError:
                                duration = None
            else:
                # 如果没有斜杠，可能是纯地区或纯时长
                if '分钟' in first_info:
                    match = re.search(r'(\d+)\s*分钟', first_info)
                    if match:
                        try:
                            duration = int(match.group(1))
                        except ValueError:
                            duration = None
                else:
                    region = first_info.strip()

        # 解析第二个info div：包含上映日期
        if len(info_divs) > 1:
            second_info = info_divs[1].xpath('string()').get(default='').strip()
            self.logger.info(f"第二个info div: {second_info}")

            # 格式：1993-07-26 上映
            # 提取日期
            match = re.search(r'(\d{4}-\d{2}-\d{2})', second_info)
            if match:
                release_date_str = match.group(1)
            else:
                # 尝试其他日期格式
                date_patterns = [
                    r'(\d{4}\.\d{2}\.\d{2})',
                    r'(\d{4}年\d{1,2}月\d{1,2}日)',
                    r'(\d{4}/\d{1,2}/\d{1,2})'
                ]

                for pattern in date_patterns:
                    match = re.search(pattern, second_info)
                    if match:
                        release_date_str = self._normalize_date(match.group(1))
                        break

        # 提取剧情简介
        description = response.css('.drama p::text').get()
        if not description:
            description = response.css('.drama::text').get()
        if description:
            description = description.strip()

        # 记录提取结果
        self.logger.info(f"提取结果 - {movie_name_zh}:")
        self.logger.info(f"  地区: {region}")
        self.logger.info(f"  时长: {duration}")
        self.logger.info(f"  上映: {release_date_str}")
        self.logger.info(f"  导演: {director}")

        # 返回数据
        movie_data = {
            'movie_name_zh': movie_name_zh,
            'movie_name_en': movie_name_en,
            'rating': rating,
            'categories': categories,
            'region': region,
            'duration': duration,
            'release_date': release_date_str,
            'description': description,
        }

        yield movie_data

    def _normalize_date(self, date_str):
        """标准化日期格式为 YYYY-MM-DD"""
        if not date_str:
            return None

        date_str = date_str.strip()

        # 替换不同的分隔符
        date_str = date_str.replace('年', '-').replace('月', '-').replace('日', '')
        date_str = date_str.replace('.', '-').replace('/', '-')

        # 确保格式正确
        match = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', date_str)
        if match:
            year = int(match.group(1))
            month = int(match.group(2))
            day = int(match.group(3))
            return f"{year:04d}-{month:02d}-{day:02d}"

        return date_str
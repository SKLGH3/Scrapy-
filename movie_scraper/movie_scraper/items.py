# Define here the models for your scraped items
#
# See documentation in:
# https://docs.scrapy.org/en/latest/topics/items.html

import scrapy

class MovieScraperItem(scrapy.Item):
    # 对应 movie_basic 表的字段
    movie_name_zh = scrapy.Field()
    movie_name_en = scrapy.Field()
    duration = scrapy.Field()
    release_date = scrapy.Field()
    rating = scrapy.Field()
    region = scrapy.Field()
    description = scrapy.Field()

    # 分类信息（列表）
    categories = scrapy.Field()
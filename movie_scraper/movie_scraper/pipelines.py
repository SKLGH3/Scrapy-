import pymysql
from itemadapter import ItemAdapter


class MovieScraperPipeline:
    def __init__(self, mysql_host, mysql_port, mysql_db, mysql_user, mysql_password):
        self.mysql_host = mysql_host
        self.mysql_port = mysql_port
        self.mysql_db = mysql_db
        self.mysql_user = mysql_user
        self.mysql_password = mysql_password

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            mysql_host=crawler.settings.get('MYSQL_HOST'),
            mysql_port=crawler.settings.get('MYSQL_PORT', 3306),
            mysql_db=crawler.settings.get('MYSQL_DATABASE'),
            mysql_user=crawler.settings.get('MYSQL_USER'),
            mysql_password=crawler.settings.get('MYSQL_PASSWORD')
        )

    def open_spider(self, spider):
        """当爬虫启动时，连接数据库。"""
        try:
            self.connection = pymysql.connect(
                host=self.mysql_host,
                port=self.mysql_port,
                user=self.mysql_user,
                password=self.mysql_password,
                database=self.mysql_db,
                charset='utf8mb4',
                cursorclass=pymysql.cursors.DictCursor
            )
            self.cursor = self.connection.cursor()
            spider.logger.info(f"✅ 成功连接到MySQL数据库: {self.mysql_db}")
        except Exception as e:
            spider.logger.error(f"❌ 连接数据库失败: {e}")
            raise

    def close_spider(self, spider):
        """当爬虫关闭时，关闭数据库连接。"""
        if hasattr(self, 'connection'):
            self.connection.close()
            spider.logger.info("✅ 数据库连接已关闭")

    def process_item(self, item, spider):
        adapter = ItemAdapter(item)

        # 记录提取到的数据
        spider.logger.debug(f"处理电影数据: {adapter.get('movie_name_zh')}")
        spider.logger.debug(f"  - 地区: {adapter.get('region')}")
        spider.logger.debug(f"  - 时长: {adapter.get('duration')}")
        spider.logger.debug(f"  - 上映日期: {adapter.get('release_date')}")
        spider.logger.debug(f"  - 分类: {adapter.get('categories')}")

        # 1. 插入或获取电影基本信息，并获取其ID
        movie_id = self._upsert_movie_basic(adapter, spider)
        if not movie_id:
            return item

        # 2. 处理分类信息
        category_names = adapter.get('categories', [])
        for i, cat_name in enumerate(category_names):
            # 插入或获取分类ID
            cat_id = self._upsert_category(cat_name, spider)
            if cat_id:
                # 建立电影与分类的关系，第一个分类设为主要分类
                is_primary = 1 if i == 0 else 0
                self._link_movie_to_category(movie_id, cat_id, is_primary, spider)

        spider.logger.info(f"✅ 成功处理电影: {adapter.get('movie_name_zh')}")
        return item

    def _upsert_movie_basic(self, adapter, spider):
        """插入电影基本信息，如果已存在则更新，并返回电影ID。"""
        try:
            # 检查是否已存在（根据中英文名）
            check_sql = """
                SELECT id FROM movie_basic
                WHERE movie_name_zh = %s AND movie_name_en = %s
            """
            self.cursor.execute(check_sql, (
                adapter.get('movie_name_zh'),
                adapter.get('movie_name_en')
            ))
            existing = self.cursor.fetchone()

            if existing:
                # 如果存在，更新字段
                movie_id = existing['id']
                update_sql = """
                    UPDATE movie_basic
                    SET duration = %s, release_date = %s, rating = %s, 
                        region = %s, director = %s, description = %s,
                        update_time = CURRENT_TIMESTAMP
                    WHERE id = %s
                """
                self.cursor.execute(update_sql, (
                    adapter.get('duration'),
                    adapter.get('release_date'),
                    adapter.get('rating'),
                    adapter.get('region'),
                    adapter.get('description'),
                    movie_id
                ))
                spider.logger.debug(f"🔄 更新电影: {adapter.get('movie_name_zh')}")
            else:
                # 如果不存在，则插入新记录
                insert_sql = """
                    INSERT INTO movie_basic
                    (movie_name_zh, movie_name_en, duration, release_date, rating, 
                     region, director, description)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """
                self.cursor.execute(insert_sql, (
                    adapter.get('movie_name_zh'),
                    adapter.get('movie_name_en'),
                    adapter.get('duration'),
                    adapter.get('release_date'),
                    adapter.get('rating'),
                    adapter.get('region'),
                    adapter.get('description')
                ))
                movie_id = self.cursor.lastrowid
                spider.logger.debug(f"📝 插入新电影: {adapter.get('movie_name_zh')}")

            self.connection.commit()
            return movie_id
        except Exception as e:
            spider.logger.error(f"❌ 处理电影基本信息失败: {e}")
            self.connection.rollback()
            return None

    def _upsert_category(self, category_name, spider):
        """插入分类信息，如果已存在则返回其ID。"""
        try:
            # 检查分类是否存在
            check_sql = "SELECT id, movie_count FROM movie_category WHERE category_name = %s"
            self.cursor.execute(check_sql, (category_name,))
            existing = self.cursor.fetchone()

            # 获取分类的英文名和描述
            category_en = self._translate_category(category_name)
            description = self._get_category_description(category_name)
            is_hot = 1 if category_name in ['剧情', '喜剧', '爱情', '动作', '科幻', '犯罪', '动画'] else 0

            if existing:
                # 如果存在，更新电影数量和可能的其他字段
                update_sql = """
                    UPDATE movie_category 
                    SET movie_count = movie_count + 1, 
                        category_en = COALESCE(%s, category_en),
                        description = COALESCE(%s, description),
                        is_hot = %s
                    WHERE id = %s
                """
                self.cursor.execute(update_sql, (
                    category_en,
                    description,
                    is_hot,
                    existing['id']
                ))
                self.connection.commit()
                return existing['id']
            else:
                # 插入新分类
                insert_sql = """
                    INSERT INTO movie_category 
                    (category_name, category_en, description, movie_count, is_hot)
                    VALUES (%s, %s, %s, %s, %s)
                """
                self.cursor.execute(insert_sql, (
                    category_name,
                    category_en,
                    description,
                    1,  # 初始电影数量
                    is_hot
                ))
                self.connection.commit()
                return self.cursor.lastrowid
        except Exception as e:
            spider.logger.error(f"❌ 处理分类失败: {category_name}, 错误: {e}")
            self.connection.rollback()
            return None

    def _translate_category(self, category_name):
        """将中文分类名翻译成英文"""
        translations = {
            '剧情': 'Drama',
            '喜剧': 'Comedy',
            '爱情': 'Romance',
            '动作': 'Action',
            '科幻': 'Sci-Fi',
            '犯罪': 'Crime',
            '动画': 'Animation',
            '悬疑': 'Mystery',
            '惊悚': 'Thriller',
            '冒险': 'Adventure',
            '奇幻': 'Fantasy',
            '战争': 'War',
            '历史': 'History',
            '传记': 'Biography',
            '歌舞': 'Musical',
            '家庭': 'Family',
            '武侠': 'Martial Arts',
            '古装': 'Costume',
            '灾难': 'Disaster',
            '西部': 'Western',
            '纪录片': 'Documentary',
            '音乐': 'Music',
            '恐怖': 'Horror',
            '运动': 'Sports',
            '短片': 'Short Film'
        }
        return translations.get(category_name, category_name)

    def _get_category_description(self, category_name):
        """为分类提供描述"""
        descriptions = {
            '剧情': '以故事叙述为主，注重角色发展和情感表达',
            '喜剧': '以幽默、搞笑为主要特点，引发观众欢笑',
            '爱情': '以浪漫关系为核心，讲述爱情故事',
            '动作': '包含大量动作场面，如打斗、追逐、爆炸等',
            '科幻': '基于科学假设，探索未来或虚构科技世界',
            '犯罪': '围绕犯罪行为、侦探破案或黑帮故事展开',
            '动画': '使用动画技术制作的电影',
            '悬疑': '充满谜团和不确定性，引发观众好奇心',
            '惊悚': '制造紧张、恐惧和悬念感',
            '冒险': '以探索未知、冒险旅程为主题',
            '奇幻': '包含魔法、神话等超自然元素',
            '战争': '以战争为背景，展现战斗和人性冲突',
            '历史': '基于历史事件或人物',
            '传记': '真实人物生平故事',
            '歌舞': '包含大量歌舞表演',
            '家庭': '适合全家观看，内容健康正面',
            '武侠': '以中国武术、侠义精神为主题',
            '古装': '古代背景的服装和场景',
            '灾难': '自然灾害或人为灾难为主题',
            '西部': '美国西部拓荒时期为背景',
            '纪录片': '记录真实事件或人物',
            '音乐': '以音乐为核心元素'
        }
        return descriptions.get(category_name, f"{category_name}类型电影")

    def _link_movie_to_category(self, movie_id, category_id, is_primary, spider):
        """建立电影与分类的关联关系。"""
        try:
            check_sql = """
                SELECT id FROM movie_to_category
                WHERE movie_id = %s AND category_id = %s
            """
            self.cursor.execute(check_sql, (movie_id, category_id))
            existing = self.cursor.fetchone()

            if not existing:
                insert_sql = """
                    INSERT INTO movie_to_category 
                    (movie_id, category_id, relation_type, is_primary, weight)
                    VALUES (%s, %s, %s, %s, %s)
                """
                relation_type = 'main' if is_primary else 'sub'
                weight = 10 if is_primary else 1

                self.cursor.execute(insert_sql, (
                    movie_id,
                    category_id,
                    relation_type,
                    is_primary,
                    weight
                ))
                self.connection.commit()
        except Exception as e:
            spider.logger.error(f"❌ 建立电影-分类关联失败: movie_id={movie_id}, category_id={category_id}, 错误: {e}")
            self.connection.rollback()
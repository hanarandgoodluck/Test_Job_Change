"""技能词库与提取。

范围控制在求职市场里真正高频的技术/工具词，不做大而全的词典：
词条越多误命中越多，「TOP20 技能」反而越脏。
"""

import re

# 词条 → 同义词（全部小写，英文按词边界匹配，中文按子串匹配）
SKILLS: dict[str, tuple[str, ...]] = {
    "Python": ("python",),
    "Java": ("java",),
    "Go": ("golang", "go语言", "go开发"),
    "C++": ("c++", "cpp"),
    "C#": ("c#", ".net", "dotnet"),
    "JavaScript": ("javascript", "js"),
    "TypeScript": ("typescript", "ts"),
    "PHP": ("php",),
    "Rust": ("rust",),
    "SQL": ("sql",),
    "MySQL": ("mysql",),
    "PostgreSQL": ("postgresql", "postgres", "pgsql"),
    "Redis": ("redis",),
    "MongoDB": ("mongodb", "mongo"),
    "Elasticsearch": ("elasticsearch", "es搜索"),
    "Kafka": ("kafka",),
    "RabbitMQ": ("rabbitmq",),
    "Docker": ("docker",),
    "Kubernetes": ("kubernetes", "k8s"),
    "Linux": ("linux",),
    "Nginx": ("nginx",),
    "Git": ("git",),
    "Flask": ("flask",),
    "Django": ("django",),
    "FastAPI": ("fastapi",),
    "Spring": ("spring", "springboot", "spring boot"),
    "React": ("react",),
    "Vue": ("vue",),
    "Node.js": ("node.js", "nodejs", "node"),
    "HTML/CSS": ("html", "css"),
    "爬虫": ("爬虫", "scrapy", "逆向"),
    "数据分析": ("数据分析", "数据挖掘"),
    "机器学习": ("机器学习", "machine learning", "ml算法"),
    "深度学习": ("深度学习", "deep learning"),
    "大模型": ("大模型", "llm", "aigc", "agent", "rag"),
    "PyTorch": ("pytorch", "torch"),
    "TensorFlow": ("tensorflow",),
    "Pandas": ("pandas", "numpy"),
    "数据仓库": ("数据仓库", "数仓", "hive", "spark", "flink"),
    "ETL": ("etl", "数据管道"),
    "自动化测试": ("自动化测试", "pytest", "selenium", "appium"),
    "性能测试": ("性能测试", "jmeter", "压测"),
    "接口测试": ("接口测试", "postman"),
    "测试开发": ("测试开发", "测开"),
    "运维": ("运维", "sre", "devops"),
    "云计算": ("云计算", "公有云", "阿里云", "腾讯云"),
    "微服务": ("微服务", "分布式"),
    "高并发": ("高并发", "高可用"),
    "小程序": ("小程序",),
    "Android": ("android",),
    "iOS": ("ios",),
    "鸿蒙": ("鸿蒙", "harmonyos"),
    "车载": ("车载", "座舱", "车机"),
    "音视频": ("音视频", "ffmpeg", "webrtc"),
    "计算机视觉": ("计算机视觉", "opencv", "图像识别", "cv算法"),
    "NLP": ("nlp", "自然语言处理"),
    "推荐算法": ("推荐算法", "推荐系统"),
    "SEO": ("seo", "独立站"),
    "Excel": ("excel", "vba"),
    "Tableau": ("tableau", "power bi", "powerbi"),
    "产品设计": ("产品设计", "需求分析"),
    "项目管理": ("项目管理", "pmp", "敏捷"),
    "英语": ("英语", "english", "英文"),
}

# 英文别名按词边界匹配，避免 go 命中 google、java 命中 javascript
_ASCII_ALIASES = {
    alias: label
    for label, aliases in SKILLS.items()
    for alias in aliases
    if re.fullmatch(r"[a-z0-9 .+#/]+", alias)
}


def _ascii_hit(alias: str, text: str) -> bool:
    pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
    return re.search(pattern, text) is not None


def extract_skills(*texts: str | None) -> list[str]:
    """从标题 / 标签 / JD 里抽技能词，按出现顺序去重返回。"""
    blob = " ".join(t for t in texts if t).lower()
    if not blob:
        return []

    hits: list[str] = []
    for label, aliases in SKILLS.items():
        for alias in aliases:
            if alias in _ASCII_ALIASES:
                if _ascii_hit(alias, blob):
                    hits.append(label)
                    break
            elif alias in blob:
                hits.append(label)
                break
    return hits
from app.seed.run import ARTICLES_DIR, parse_article
from app.services.knowledge import slugify


def test_slugify():
    assert slugify("Agentic UX: what judges look for!") == "agentic-ux-what-judges-look-for"


def test_every_seed_article_parses_with_title_and_body():
    files = sorted(ARTICLES_DIR.glob("*.md"))
    assert len(files) >= 8
    for path in files:
        article = parse_article(path)
        assert article["title"] and article["body"], path.name
        assert not article["body"].startswith("---"), path.name

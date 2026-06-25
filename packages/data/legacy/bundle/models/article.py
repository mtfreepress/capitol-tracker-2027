import re

from bundle.functions import standard_lawmaker_names


def _gov_tag_test(tag):
    return bool(re.search(r'(Greg Gianforte|Steve Bullock)', tag))


def _bill_tag_test(tag):
    return bool(re.search(r'(House|Senate|Joint) (Bill|Resolution) [0-9]{1,4}', tag))


def _lawmaker_tag_test(tag):
    return tag in standard_lawmaker_names


def _clean_bill_tag(tag):
    return (
        tag
        .replace('House ', 'H')
        .replace('Senate ', 'S')
        .replace('Joint', 'J')
        .replace('Bill', 'B')
        .replace('Resolution', 'R')
    )


class Article:
    def __init__(self, article):
        self.tags = article.get('tags') or []
        self.data = {
            'title': article.get('title'),
            'category': (article.get('categories') or [None])[0],
            'subtitle': '',
            'date': article.get('date'),
            'link': article.get('link'),
            'author': article.get('author'),
            'imageUrl': article.get('featuredImage'),
            'billTags': [_clean_bill_tag(t) for t in self.tags if _bill_tag_test(t)],
            'lawmakerTags': [t for t in self.tags if _lawmaker_tag_test(t)],
            'governorTags': [t for t in self.tags if _gov_tag_test(t)],
        }

    def export(self):
        return dict(self.data)

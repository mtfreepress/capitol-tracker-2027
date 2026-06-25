class GovernorPage:
    def __init__(self, text, articles):
        self.data = {
            'text': text,
            'articles': articles,
        }

    def export(self):
        return dict(self.data)

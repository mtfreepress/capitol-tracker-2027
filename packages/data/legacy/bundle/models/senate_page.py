from bundle.functions import get_legislative_leader_details


class SenatePage:
    def __init__(self, text, lawmakers):
        self.data = {
            'text': text,
            'leadership': [
                get_legislative_leader_details(lawmakers, 'Senate President'),
                get_legislative_leader_details(lawmakers, 'Senate Majority Leader'),
                get_legislative_leader_details(lawmakers, 'Senate Minority Leader'),
            ],
        }

    def export(self):
        return dict(self.data)

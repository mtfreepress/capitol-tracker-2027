from bundle.functions import get_legislative_leader_details


class HousePage:
    def __init__(self, text, lawmakers):
        self.data = {
            'text': text,
            'leadership': [
                get_legislative_leader_details(lawmakers, 'Speaker of the House'),
                get_legislative_leader_details(lawmakers, 'House Majority Leader'),
                get_legislative_leader_details(lawmakers, 'House Minority Leader'),
            ],
        }

    def export(self):
        return dict(self.data)

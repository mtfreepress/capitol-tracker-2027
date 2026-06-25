class VotingAnalysis:
    def __init__(self, votes):
        self.votes = votes

        for vote in self.votes:
            motion_passed = vote.data.get('motionPassed')
            gop_supported = vote.data.get('gopSupported')
            dem_supported = vote.data.get('demSupported')
            for v in vote.votes:
                lawmaker_vote = v.get('option')
                v['voteOutcome'] = motion_passed
                v['lawmakerPresent'] = lawmaker_vote in ('Y', 'N')
                v['lawmakerOnWinningSide'] = (
                    (lawmaker_vote == 'Y' and motion_passed) or
                    (lawmaker_vote == 'N' and not motion_passed)
                )
                v['lawmakerWithGopCaucus'] = (
                    (lawmaker_vote == 'Y' and gop_supported) or
                    (lawmaker_vote == 'N' and not gop_supported)
                )
                v['lawmakerWithDemCaucus'] = (
                    (lawmaker_vote == 'Y' and dem_supported) or
                    (lawmaker_vote == 'N' and not dem_supported)
                )

        ballots = [v for vote in self.votes for v in vote.votes]
        lawmaker_names = list(dict.fromkeys(b['name'] for b in ballots))

        self.lawmakers = []
        for name in lawmaker_names:
            party = next((b['party'] for b in ballots if b['name'] == name), None)
            ballots_by_lawmaker = [b for b in ballots if b['name'] == name]
            votes_present = [b for b in ballots_by_lawmaker if b.get('lawmakerPresent')]
            votes_on_winning_side = sum(1 for b in ballots_by_lawmaker if b.get('lawmakerOnWinningSide'))
            votes_with_gop = sum(1 for b in ballots_by_lawmaker if b.get('lawmakerWithGopCaucus'))
            votes_with_dem = sum(1 for b in ballots_by_lawmaker if b.get('lawmakerWithDemCaucus'))
            num_present = len(votes_present)
            self.lawmakers.append({
                'name': name,
                'party': party,
                'numVotesCast': len(ballots_by_lawmaker),
                'numVotesNotPresent': sum(1 for b in ballots_by_lawmaker if not b.get('lawmakerPresent')),
                'numVotesPresent': num_present,
                'votesOnWinningSide': votes_on_winning_side,
                'fractionVotesOnWinningSide': votes_on_winning_side / num_present if num_present else 0,
                'votesWithGopCaucus': votes_with_gop,
                'fractionVotesWithGopCaucus': votes_with_gop / num_present if num_present else 0,
                'votesWithDemCaucus': votes_with_dem,
                'fractionVotesWithDemCaucus': votes_with_dem / num_present if num_present else 0,
            })

        def _avg(data, accessor):
            if not data:
                return 0
            return sum(accessor(d) for d in data) / len(data)

        dems = [l for l in self.lawmakers if l['party'] == 'D']
        gops = [l for l in self.lawmakers if l['party'] == 'R']

        self.averages = {
            'averageAbsences': _avg(self.lawmakers, lambda d: d['numVotesNotPresent']),
            'averageVotesOnWinningSideGop': _avg(gops, lambda d: d['fractionVotesOnWinningSide']),
            'averageVotesOnWinningSideDem': _avg(dems, lambda d: d['fractionVotesOnWinningSide']),
            'averageVotesWithGopCaucusGop': _avg(gops, lambda d: d['fractionVotesWithGopCaucus']),
            'averageVotesWithGopCaucusDem': _avg(dems, lambda d: d['fractionVotesWithGopCaucus']),
            'averageVotesWithDemCaucusGop': _avg(gops, lambda d: d['fractionVotesWithDemCaucus']),
            'averageVotesWithDemCaucusDem': _avg(dems, lambda d: d['fractionVotesWithDemCaucus']),
        }

    def get_lawmaker_stats(self, name):
        lawmaker_stats = next((l for l in self.lawmakers if l['name'] == name), None)
        if not lawmaker_stats:
            return {**self.averages}
        return {**lawmaker_stats, **self.averages}

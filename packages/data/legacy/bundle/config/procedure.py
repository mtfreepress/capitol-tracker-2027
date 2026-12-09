VOTE_THRESHOLD_MAPPING = {
    'TWO_THIRDS_LEGISLATURE': '2/3 of Entire Legislature',
    'THREE_FOURTHS': '3/4 of Each House',
    'TWO_THIRDS': '2/3 of Each House',
    'SIMPLE': 'Simple',
    'THREE_FIFTHS': 'Three-Fifths',
}

VOTE_THRESHOLDS = [
    '2/3 of Entire Legislature',
    '3/4 of Each House',
    '2/3 of Each House',
    'Simple',
    'Three-Fifths',
]

BILL_TYPES = [
    # bill is raw bill data; bill['key'] is the un-urlized bill number, e.g. 'HB 205'
    {
        'key': 'constitutional amendment',
        'test': lambda bill: 'Constitutional Amendment Proposals' in [s['subject'] for s in bill.get('subjects', [])],
        'steps': ['introduced', 'first committee', 'first chamber', 'second chamber'],
    },
    {
        'key': 'referendum',
        'test': lambda bill: 'Referendum' in [s['subject'] for s in bill.get('subjects', [])],
        'steps': ['introduced', 'first committee', 'first chamber', 'second chamber'],
    },
    {
        'key': 'revenue resolution',
        'test': lambda bill: 'Revenue Estimating Resolution' in [s['subject'] for s in bill.get('subjects', [])],
        'steps': ['introduced', 'first committee', 'first chamber', 'second chamber'],
    },
    {
        'key': 'study resolution',
        'test': lambda bill: 'Legislature, Interim Studies' in [s['subject'] for s in bill.get('subjects', [])],
        'steps': ['introduced', 'first committee', 'first chamber', 'second chamber'],
    },
    {
        'key': 'house resolution',
        'test': lambda bill: bill['key'][:2] == 'HR',
        'steps': ['introduced', 'first committee', 'first chamber'],
    },
    {
        'key': 'senate resolution',
        'test': lambda bill: bill['key'][:2] == 'SR',
        'steps': ['introduced', 'first committee', 'first chamber'],
    },
    {
        'key': 'joint resolution',
        'test': lambda bill: bill['key'][:2] in ('HJ', 'SJ'),
        'steps': ['introduced', 'first committee', 'first chamber', 'second chamber'],
    },
    {
        'key': 'budget bill',
        'test': lambda bill: bill['key'] in [
            'HB 1', 'HB 2', 'HB 3', 'HB 4', 'HB 5',
            'HB 6', 'HB 7', 'HB 8', 'HB 9', 'HB 10',
            'HB 11', 'HB 12', 'HB 13', 'HB 14', 'HB 15',
        ],
        'steps': ['introduced', 'first committee', 'first chamber', 'second chamber', 'reconciliation', 'governor'],
    },
    {
        'key': 'house bill',
        'test': lambda bill: bill['key'][:2] == 'HB',
        'steps': ['introduced', 'first committee', 'first chamber', 'second chamber', 'reconciliation', 'governor'],
    },
    {
        'key': 'senate bill',
        'test': lambda bill: bill['key'][:2] == 'SB',
        'steps': ['introduced', 'first committee', 'first chamber', 'second chamber', 'reconciliation', 'governor'],
    },
]

BILL_STATUSES = [
    {'key': 'In Drafting Process', 'step': 'Drafting', 'label': 'In drafting', 'status': 'not introduced', 'statusAtSessionEnd': 'not introduced'},

    # first-house
    {'key': 'In First House--Introduced', 'step': 'First chamber', 'label': 'Introduced', 'status': 'live', 'statusAtSessionEnd': 'failed'},
    {'key': 'In First House Committee--Nontabled', 'step': 'First chamber', 'label': 'In committee', 'status': 'live', 'statusAtSessionEnd': 'failed'},
    {'key': 'In First House Committee--Tabled', 'step': 'First chamber', 'label': 'Tabled in committee', 'status': 'stalled', 'statusAtSessionEnd': 'failed'},
    {'key': 'In First House--Out of Committee', 'step': 'First chamber', 'label': 'Out of committee', 'status': 'live', 'statusAtSessionEnd': 'failed'},
    {'key': 'In First House--Through 2nd Reading', 'step': 'First chamber', 'label': 'Passed second reading vote', 'status': 'live', 'statusAtSessionEnd': 'failed'},
    {'key': 'In First House--Through 3rd Reading', 'step': 'First chamber', 'label': 'Passed chamber', 'status': 'live', 'statusAtSessionEnd': 'failed'},

    # second-house
    {'key': 'Transmitted to Second House', 'step': 'Second chamber', 'label': 'Transmitted', 'status': 'live', 'statusAtSessionEnd': 'failed'},
    {'key': 'In Second House Committee--Nontabled', 'step': 'Second chamber', 'label': 'In committee', 'status': 'live', 'statusAtSessionEnd': 'failed'},
    {'key': 'In Second House Committee--Tabled', 'step': 'Second chamber', 'label': 'Tabled', 'status': 'stalled', 'statusAtSessionEnd': 'failed'},
    {'key': 'In Second House--Out of Committee', 'step': 'Second chamber', 'label': 'On floor', 'status': 'live', 'statusAtSessionEnd': 'failed'},
    {'key': 'In Second House--Through 2nd Reading', 'step': 'Second chamber', 'label': 'Passed 2nd reading vote', 'status': 'live', 'statusAtSessionEnd': 'failed'},
    {'key': 'In Second House--Through 3rd Reading', 'step': 'Second chamber', 'label': 'Passed chamber', 'status': 'live', 'statusAtSessionEnd': 'failed'},

    # reconciliation
    {'key': 'Returned to First House with Second House Amendments', 'step': 'Reconciliation', 'label': 'In reconciliation', 'status': 'live', 'statusAtSessionEnd': 'failed'},
    {'key': 'In Process to Consider Second House Amendments', 'step': 'Reconciliation', 'label': 'In reconciliation', 'status': 'live', 'statusAtSessionEnd': 'failed'},
    {'key': 'In Conference or Free Conference Committee Process', 'step': 'Reconciliation', 'label': 'In reconciliation', 'status': 'live', 'statusAtSessionEnd': 'failed'},

    # Passed Legislature
    {'key': 'Passed By Legislature--Enrolling and Final Preparation Process', 'step': 'Through Legislature', 'label': 'Passed both chambers', 'status': 'live', 'statusAtSessionEnd': 'pending, passed legislature'},

    # governor's desk
    {'key': 'Transmitted to Governor', 'step': 'Governor', 'label': 'Before governor', 'status': 'live', 'statusAtSessionEnd': 'pending, passed legislature'},
    {'key': "Returned With Governor's Proposed Amendments or Line Item Veto", 'step': 'Governor', 'label': 'Changes suggested', 'status': 'live', 'statusAtSessionEnd': 'pending, passed legislature'},
    {'key': "In Process to Consider Governor's Proposed Amendments or Line Item Veto", 'step': 'Governor', 'label': 'Changes suggested', 'status': 'live', 'statusAtSessionEnd': 'pending, passed legislature'},
    {'key': "In Process to Attempt Override of Governor 's Veto", 'step': 'Governor', 'label': 'Veto override attempt', 'status': 'live', 'statusAtSessionEnd': 'pending, passed legislature'},

    # Final markers
    {'key': 'Probably Dead', 'label': '', 'step': 'Failed', 'status': 'stalled', 'statusAtSessionEnd': 'failed'},
    {'key': 'Became Law', 'label': '', 'step': 'Passed', 'status': 'became-law', 'statusAtSessionEnd': 'became law'},
]

# Bill progression flags — used as keys in action dicts
# (All flags default to False/absent when not set)

ACTIONS = [
    # Introduction
    {'key': 'Introduced', 'isMajor': True, 'isHighlight': True, 'introduction': True},
    # Committee hearing
    {'key': 'Hearing', 'isMajor': True, 'hearing': True},

    # general committee actions
    {'key': 'Tabled in Committee', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'secondChamberAction': True, 'failed': True, 'tabled': True},
    {'key': 'Taken from Table in Committee', 'isMajor': True, 'committeeAction': True, 'secondChamberAction': True},
    {'key': 'Committee Vote Failed; Remains in Committee', 'isMajor': True, 'committeeAction': True, 'secondChamberAction': True},
    {'key': 'Reconsidered Previous Action; Remains in Committee', 'isMajor': True, 'committeeAction': True, 'secondChamberAction': True},
    # Resolution committee actions
    {'key': 'Committee Executive Action--Resolution Adopted', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'secondChamberAction': True, 'advanced': True},
    {'key': 'Committee Executive Action--Resolution Adopted as Amended', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'secondChamberAction': True, 'advanced': True, 'amended': True},
    {'key': 'Committee Executive Action--Resolution Not Adopted', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'secondChamberAction': True, 'failed': True},
    {'key': 'Committee Executive Action--Resolution Not Adopted as Amended', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'secondChamberAction': True, 'failed': True},
    # first chamber committee actions
    {'key': 'Committee Executive Action--Bill Passed', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'advanced': True},
    {'key': 'Committee Executive Action--Bill Passed as Amended', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'advanced': True, 'amended': True},
    {'key': 'Committee Executive Action--Bill Not Passed', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'failed': True},
    {'key': 'Committee Executive Action--Bill Not Passed as Amended', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'failed': True},
    {'key': 'Committee Report--Bill Passed', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'advanced': True},
    # second chamber committee actions
    {'key': 'Committee Executive Action--Bill Concurred', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'advanced': True},
    {'key': 'Committee Executive Action--Bill Concurred as Amended', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'advanced': True, 'amended': True},
    {'key': 'Committee Executive Action--Bill Not Concurred', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'secondChamberAction': True, 'failed': True},
    {'key': 'Committee Executive Action--Bill Not Concurred as Amended', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'secondChamberAction': True, 'failed': True},
    # Blast motions
    {'key': 'Taken from Committee; Placed on 2nd Reading', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'secondChamberAction': True, 'advanced': True, 'blasted': True},

    # first chamber floor votes
    {'key': '2nd Reading Passed', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'floorDebate': True, 'preliminaryPassage': True},
    {'key': '2nd Reading Not Passed', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'secondChamberAction': True, 'floorDebate': True, 'failed': True},
    {'key': '2nd Reading Not Passed as Amended', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'floorDebate': True, 'failed': True},
    {'key': '2nd Reading Not Passed; 3rd Reading Vote Required', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'floorDebate': True, 'failed': True},
    {'key': '2nd Reading Pass as Amended Motion Failed', 'isMajor': True, 'firstChamberFloorAction': True, 'floorDebate': True, 'failed': True},
    {'key': '2nd Reading Pass Motion Failed', 'isMajor': True, 'firstChamberFloorAction': True, 'floorDebate': True, 'failed': True},
    {'key': '2nd Reading Passed as Amended', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'floorDebate': True, 'preliminaryPassage': True, 'amended': True},
    {'key': '3rd Reading Passed', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'advanced': True, 'finalPassage': True},
    # resolutions
    {'key': 'Resolution Adopted', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'floorDebate': True, 'secondChamberAction': True, 'finalPassage': True},
    {'key': 'Resolution Not Adopted', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'floorDebate': True, 'secondChamberAction': True, 'failed': True},
    {'key': 'Resolution Failed', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'floorDebate': True, 'secondChamberAction': True, 'failed': True},
    {'key': 'Adverse Committee Report Adopted', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'secondChamberAction': True, 'failed': True},
    # some constitutional amendments
    {'key': '2nd Reading Pass Motion Failed; 3rd Reading Vote Required', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'floorDebate': True, 'advanced': True},
    {'key': '3rd Reading Failed; 2nd House Vote Required', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'advanced': True, 'finalPassage': True},

    # 2005 session
    {'key': '2nd Reading Passed as Amended on Voice Vote', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'amended': True, 'preliminaryPassage': True},
    {'key': '2nd Reading Passed on Voice Vote', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'preliminaryPassage': True},
    {'key': 'Placed on Consent Calendar', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True},

    # second chamber floor votes
    {'key': '2nd Reading Concurred', 'isMajor': True, 'isHighlight': True, 'secondChamberAction': True, 'floorDebate': True, 'preliminaryPassage': True},
    {'key': '2nd Reading Not Concurred', 'isMajor': True, 'isHighlight': True, 'secondChamberAction': True, 'floorDebate': True, 'failed': True},
    {'key': '2nd Reading Concurred as Amended', 'isMajor': True, 'isHighlight': True, 'secondChamberAction': True, 'floorDebate': True, 'preliminaryPassage': True, 'amended': True},
    {'key': '2nd Reading Senate Amendments Not Concur Motion Failed', 'isMajor': True, 'isHighlight': True, 'floorDebate': True, 'secondChamberAction': True},
    {'key': '2nd Reading Not Concurred as Amended', 'isMajor': True, 'isHighlight': True, 'secondChamberAction': True, 'floorDebate': True, 'failed': True},
    {'key': '2nd Reading Concur Motion Failed', 'isMajor': True, 'secondChamberAction': True, 'failed': True},
    {'key': '2nd Reading Concur as Amended Motion Failed', 'isMajor': True, 'secondChamberAction': True, 'failed': True},
    {'key': '3rd Reading Concurred', 'isMajor': True, 'isHighlight': True, 'secondChamberAction': True, 'advanced': True, 'finalPassage': True},
    # amendment votes
    {'key': '2nd Reading Motion to Amend Carried', 'isMajor': True, 'amended': True},
    {'key': '2nd Reading Motion to Amend Failed', 'isMajor': True},
    # 2005 session
    {'key': '2nd Reading Concurred on Voice Vote', 'isMajor': True, 'isHighlight': True, 'secondChamberAction': True, 'preliminaryPassage': True},
    {'key': '2nd Reading Concurred as Amended on Voice Vote', 'isMajor': True, 'isHighlight': True, 'secondChamberAction': True, 'preliminaryPassage': True, 'amended': True},

    # either house floor votes
    {'key': '3rd Reading Failed', 'isMajor': True, 'isHighlight': True, 'firstChamberFloorAction': True, 'secondChamberAction': True, 'failed': True},
    {'key': '2nd Reading Indefinitely Postponed', 'isMajor': True, 'firstChamberFloorAction': True, 'secondChamberAction': True, 'failed': True},

    # Reconciliation votes
    {'key': '2nd Reading Senate Amendments Concurred', 'isMajor': True, 'isHighlight': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': '2nd Reading Senate Amendments Not Concurred', 'isMajor': True, 'isHighlight': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': '2nd Reading House Amendments Concurred', 'isMajor': True, 'isHighlight': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': '2nd Reading House Amendments Not Concurred', 'isMajor': True, 'isHighlight': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': '2nd Reading House Amendments Concur Motion Failed', 'isMajor': True, 'isHighlight': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': '2nd Reading House Amendments Not Concur Motion Failed', 'isMajor': True, 'isHighlight': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': '2nd Reading Concur Motion Failed; 3rd Reading Vote Required', 'isMajor': True, 'isHighlight': True, 'floorDebate': True, 'reconciliationAction': True},

    {'key': '2nd Reading Conference Committee Report Adopted', 'isMajor': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': '2nd Reading Free Conference Committee Report Adopted', 'isMajor': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': '2nd Reading Conference Committee Report Rejected', 'isMajor': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': '2nd Reading Free Conference Committee Report Rejected', 'isMajor': True, 'floorDebate': True, 'reconciliationAction': True},

    {'key': "2nd Reading Governor's Proposed Amendments Adopt Motion Failed", 'isMajor': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': "2nd Reading Governor's Proposed Amendments Adopted", 'isMajor': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': "2nd Reading Governor's Proposed Amendments Not Adopted", 'isMajor': True, 'floorDebate': True, 'reconciliationAction': True},
    {'key': "2nd Reading Governor's Proposed Amendments Not Adopt Motion Failed", 'isMajor': True, 'floorDebate': True, 'reconciliationAction': True},

    {'key': '3rd Reading Passed as Amended by House', 'isMajor': True, 'isHighlight': True, 'reconciliationAction': True, 'advanced': True},
    {'key': '3rd Reading Not Passed as Amended by House', 'isMajor': True, 'isHighlight': True, 'reconciliationAction': True, 'failed': True},
    {'key': '3rd Reading Passed as Amended by Senate', 'isMajor': True, 'isHighlight': True, 'reconciliationAction': True, 'advanced': True},
    {'key': '3rd Reading Not Passed as Amended by Senate', 'isMajor': True, 'isHighlight': True, 'reconciliationAction': True, 'failed': True},

    {'key': '3rd Reading Conference Committee Report Adopted', 'isMajor': True, 'reconciliationAction': True, 'advanced': True},
    {'key': '3rd Reading Conference Committee Report Rejected', 'isMajor': True, 'reconciliationAction': True},
    {'key': '3rd Reading Free Conference Committee Report Adopted', 'isMajor': True, 'reconciliationAction': True, 'advanced': True},
    {'key': "3rd Reading Governor's Proposed Amendments Adopted", 'isMajor': True, 'reconciliationAction': True, 'advanced': True},

    # Governor
    {'key': 'Vetoed by Governor', 'isMajor': True, 'isHighlight': True, 'governorAction': True, 'failed': True, 'vetoed': True},
    {'key': 'Signed by Governor', 'isMajor': True, 'isHighlight': True, 'governorAction': True, 'signed': True},
    {'key': "Returned with Governor's Proposed Amendments", 'isMajor': True, 'isHighlight': True, 'governorAction': True, 'amendmentSuggested': True},
    {'key': "Returned with Governor's Line-item Veto", 'isMajor': True, 'isHighlight': True, 'governorAction': True, 'lineItemVetoed': True},
    {'key': 'Veto Overridden in Senate', 'isMajor': True, 'isHighlight': True, 'governorAction': True, 'vetoed': True, 'vetoOverriddenSenate': True},
    {'key': 'Veto Overridden in House', 'isMajor': True, 'isHighlight': True, 'governorAction': True, 'vetoed': True, 'vetoOverriddenHouse': True},
    {'key': 'Veto Overridden by Legislature', 'isMajor': True, 'isHighlight': True, 'governorAction': True, 'vetoed': True, 'vetoOverridden': True},
    {'key': 'Veto Override Vote Mail Poll in Progress', 'isMajor': True, 'governorAction': True, 'failed': True, 'vetoed': True, 'vetoOverridePending': True},
    {'key': 'Veto Override Failed in Legislature', 'isMajor': True, 'governorAction': True, 'failed': True, 'vetoed': True, 'vetoOverrideFailed': True},
    {'key': 'Veto Override Motion Failed in House', 'isMajor': True, 'governorAction': True, 'failed': True, 'vetoed': True, 'vetoOverrideFailed': True},
    {'key': 'Veto Override Motion Failed in Senate', 'isMajor': True, 'governorAction': True, 'failed': True, 'vetoed': True, 'vetoOverrideFailed': True},
    {'key': 'Line-item Veto Override Failed', 'isMajor': True, 'governorAction': True, 'failed': True, 'vetoed': True, 'vetoOverrideFailed': True},

    # Other major votes
    {'key': 'Motion Carried', 'isMajor': True},
    {'key': 'Motion Failed', 'isMajor': True},
    {'key': 'Motion to Reconsider Failed', 'isMajor': True},
    {'key': 'On Motion Rules Suspended', 'isMajor': True},
    {'key': 'Reconsidered Previous Action; Placed on 2nd Reading', 'isMajor': True},
    {'key': 'Reconsidered Previous Action; Remains in 2nd Reading Process', 'isMajor': True},
    {'key': 'Reconsidered Previous Action; Remains in 3rd Reading Process', 'isMajor': True},
    {'key': 'Reconsidered Previous Act; Remains in 2nd Reading FCC Process', 'isMajor': True},
    {'key': 'Rules Suspended to Accept Late Return of Amended Bill', 'isMajor': True},
    {'key': 'Segregated from Committee of the Whole Report', 'isMajor': True},

    # Transmittal milestones
    {'key': 'Transmitted to House', 'isMajor': True},
    {'key': 'Transmitted to Senate', 'isMajor': True},
    {'key': 'Transmitted to Governor', 'isMajor': True, 'transmittedToGovernor': True},

    # Committee referrals
    {'key': 'Referred to Committee', 'isMajor': True, 'committeeReferral': True},
    {'key': 'Rereferred to Committee', 'isMajor': True, 'committeeReferral': True, 'committeeSubsequentReferral': True},
    {'key': 'Taken from 2nd Reading; Rereferred to Committee', 'isMajor': True, 'committeeReferral': True},

    # Other major, no votes expected
    {'key': 'First Reading', 'isMajor': True, 'introduction': True},
    {'key': "Bill Not Heard at Sponsor's Request", 'isMajor': True, 'committeeAction': True, 'withdrawn': True},
    {'key': 'Bill Withdrawn per House Rule H30-50(3)(b)', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'withdrawn': True},
    {'key': 'Bill Withdrawn', 'isMajor': True, 'isHighlight': True, 'committeeAction': True, 'withdrawn': True},
    {'key': 'Taken from 3rd Reading; Placed on 2nd Reading', 'isMajor': True},
    {'key': 'Returned to House', 'isMajor': True},
    {'key': 'Returned to Senate', 'isMajor': True},
    {'key': 'Returned to House with Amendments', 'isMajor': True},
    {'key': 'Returned to Senate with Amendments', 'isMajor': True},
    {'key': "Transmitted to Senate for Consideration of Governor's Proposed Amendments", 'isMajor': True},
    {'key': "Transmitted to House for Consideration of Governor's Proposed Amendments", 'isMajor': True},
    {'key': "Returned to Senate Concurred in Governor's Proposed Amendments", 'isMajor': True},
    {'key': "Returned to Senate Not Concurred in Governor's Proposed Amendments", 'isMajor': True},
    {'key': "Returned to House Concurred in Governor's Proposed Amendments", 'isMajor': True},
    {'key': "Returned to House Not Concurred in Governor's Proposed Amendments", 'isMajor': True},
    {'key': 'Rules Suspended to Accept Late Transmittal of Bill', 'isMajor': True},

    # Deadlines
    {'key': 'Missed Deadline for General Bill Transmittal', 'isMajor': True, 'committeeAction': True, 'failed': True, 'missedDeadline': True},
    {'key': 'Missed Deadline for Revenue Bill Transmittal', 'isMajor': True, 'committeeAction': True, 'failed': True, 'missedDeadline': True},
    {'key': 'Missed Deadline for Appropriation Bill Transmittal', 'isMajor': True, 'committeeAction': True, 'failed': True, 'missedDeadline': True},
    {'key': 'Missed Deadline for Referendum Proposal Transmittal', 'isMajor': True, 'committeeAction': True, 'failed': True, 'missedDeadline': True},
    {'key': 'Missed Deadline for Revenue Estimating Resolution Transmittal', 'isMajor': True, 'committeeAction': True, 'failed': True, 'missedDeadline': True},

    # Ultimate outcomes
    {'key': 'Died in Standing Committee', 'isMajor': True, 'ultimatelyFailed': True},
    {'key': 'Died in Process', 'isMajor': True, 'firstChamberFloorAction': True, 'ultimatelyFailed': True},
    {'key': 'Chapter Number Assigned', 'isMajor': True, 'ultimatelyPassed': True, 'secretaryOfStateAction': True},
    {'key': 'Filed with Secretary of State', 'isMajor': True, 'ultimatelyPassed': True},

    # conference committees
    {'key': 'Free Conference Committee Appointed', 'isMajor': True},
    {'key': 'Free Conference Committee Report Received', 'isMajor': True},
    {'key': 'Conference Committee Appointed', 'isMajor': True},
    {'key': 'Conference Committee Report Received', 'isMajor': True},
    {'key': '2nd Reading Free Conference Committee Report Adopt Motion Failed', 'isMajor': True},

    # Minor actions (exclude from default bill table view)
    {'key': 'Drafter Assigned', 'inDrafting': True},
    {'key': 'Draft Request Received', 'inDrafting': True, 'draftRequest': True},
    {'key': 'Bill Draft Text Available Electronically', 'inDrafting': True, 'draftReady': True},
    {'key': 'Draft Back for Redo', 'inDrafting': True},
    {'key': 'Draft Back for Requester Changes', 'inDrafting': True},
    {'key': 'Draft On Hold', 'inDrafting': True},
    {'key': 'Draft Ready for Delivery', 'inDrafting': True},
    {'key': 'Draft Taken Off Hold', 'inDrafting': True},
    {'key': 'Draft Taken by Drafter', 'inDrafting': True},
    {'key': 'Draft in Assembly', 'inDrafting': True},
    {'key': 'Draft in Edit', 'inDrafting': True},
    {'key': 'Draft in Final Drafter Review', 'inDrafting': True},
    {'key': 'Draft in Input/Proofing', 'inDrafting': True},
    {'key': 'Draft in Legal Review', 'inDrafting': True},
    {'key': 'Draft to Drafter - Edit Review', 'inDrafting': True},
    {'key': 'Draft to Drafter - Edit Review [CMD]', 'inDrafting': True},
    {'key': 'Draft to Drafter - Edit Review [KWK]', 'inDrafting': True},
    {'key': 'Draft to Drafter - Edit Review [SMH]', 'inDrafting': True},
    {'key': 'Draft to Requester for Review', 'inDrafting': True},
    {'key': 'Executive Director Final Review', 'inDrafting': True},
    {'key': 'Executive Director Review', 'inDrafting': True},
    {'key': 'Draft Delivered to Requester', 'draftToSponsor': True},

    {'key': 'Fiscal Note Printed'},
    {'key': 'Fiscal Note Probable'},
    {'key': 'Fiscal Note Received'},
    {'key': 'Fiscal Note Requested'},
    {'key': 'Fiscal Note Requested (Local Government Fiscal Impact)'},
    {'key': 'Fiscal Note Received (Local Government Fiscal Impact)'},
    {'key': 'Fiscal Note Signed (Local Government Fiscal Impact)'},
    {'key': 'Fiscal Note Printed (Local Government Fiscal Impact)'},
    {'key': 'Fiscal Note Signed'},
    {'key': 'Fiscal Note Unsigned'},
    {'key': 'Pre-Introduction Letter Sent'},
    {'key': 'Printed - Enrolled Version Available'},
    {'key': 'Printed - New Version Available'},
    {'key': 'Returned from Enrolling'},
    {'key': 'Revised Fiscal Note Printed'},
    {'key': 'Revised Fiscal Note Printed (Local Government Fiscal Impact)'},
    {'key': 'Revised Fiscal Note Received'},
    {'key': 'Revised Fiscal Note Requested'},
    {'key': 'Revised Fiscal Note Signed'},
    {'key': 'Fiscal Impact Unchanged'},
    {'key': 'Scheduled for 2nd Reading', 'scheduledForFloorDebate': True},
    {'key': '2nd Reading Pass Consideration'},
    {'key': '2nd Reading Indefinitely Postpone Motion Failed'},
    {'key': 'Scheduled for 3rd Reading', 'scheduledForFinalVote': True},
    {'key': '3rd Reading Pass Consideration'},
    {'key': 'Scheduled for Executive Action'},
    {'key': 'Sent to Enrolling'},
    {'key': 'Signed by Speaker'},
    {'key': 'Signed by President'},
    {'key': 'Sponsor List Modified'},
    {'key': 'Sponsor Rebuttal to Fiscal Note Printed'},
    {'key': 'Sponsor Rebuttal to Fiscal Note Received'},
    {'key': 'Sponsor Rebuttal to Fiscal Note Requested'},
    {'key': 'Sponsor Rebuttal to Fiscal Note Signed'},
    {'key': 'Sponsors Engrossed'},
    {'key': 'Legal Review Note'},
    {'key': 'Introduced Bill Text Available Electronically'},
    {'key': 'Clerical Corrections Made - New Version Available'},
    {'key': 'Veto Override Vote Mail Poll Letter Being Prepared'},
    {'key': 'Conference Committee Dissolved'},
    {'key': 'Free Conference Committee Dissolved'},
    {'key': 'Special Note'},
    {'key': 'Hearing Canceled'},
    {'key': 'Amendments Available'},
    {'key': 'Draft Canceled'},
    # Committee reports (redundant with Executive Action)
    {'key': 'Committee Report--Resolution Adopted'},
    {'key': 'Committee Report--Bill Not Passed'},
    {'key': 'Committee Report--Bill Not Concurred'},
    {'key': 'Committee Report--Bill Passed'},
    {'key': 'Committee Report--Bill Passed as Amended'},
    {'key': 'Committee Report--Bill Concurred as Amended'},
    {'key': 'Committee Report--Bill Concurred'},
    {'key': 'Committee Report--Resolution Adopted as Amended'},
    {'key': 'Committee Report--Resolution Not Adopted'},
]

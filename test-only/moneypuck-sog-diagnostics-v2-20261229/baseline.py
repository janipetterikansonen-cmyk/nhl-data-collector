"""Read-only extraction of exact production functions at a6ff7ea563bd163eef4ec6dfe95a7e618e8e244d. No main, network or file writes."""
import csv, io, math, zipfile
from collections import defaultdict
SEASON = 2026
SEASON = 2026
FIELDS = {
    'shotID', 'game_id', 'period', 'teamCode',
    'homeTeamCode', 'awayTeamCode',
    'xGoal', 'goal', 'event'
}

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def team(t):
    return {
        'NJ': 'NJD',
        'LA': 'LAK',
        'SJ': 'SJS',
        'TB': 'TBL',
        'MON': 'MTL'
    }.get(t, t)

def game_id(s):
    n = int(s)
    if 0 < n < 1000000:
        n += SEASON * 1000000
    check(
        str(n).startswith(str(SEASON))
        and len(str(n)) == 10,
        'Wrong season game ID'
    )
    return n

def load_shots(blob, wanted):
    grouped = defaultdict(list)

    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = [
            n for n in z.namelist()
            if n.rsplit('/', 1)[-1]
            == f'shots_{SEASON}.csv'
        ]

        check(
            len(names) == 1,
            'Expected season shot CSV not found'
        )

        with z.open(names[0]) as f:
            reader = csv.DictReader(
                io.TextIOWrapper(
                    f, encoding='utf-8-sig'
                )
            )

            check(
                FIELDS <= set(reader.fieldnames or []),
                'Missing shot columns'
            )

            for row in reader:
                gid = game_id(row['game_id'])
                if gid in wanted:
                    grouped[gid].append(row)

    return grouped

def summarize(rows, result):
    d = result['official_payload']
    h = team(d['homeTeam']['abbrev'])
    a = team(d['awayTeam']['abbrev'])

    check(
        d['gameState'] == 'OFF'
        and d['id'] == result['nhl_game_id'],
        'Official identity mismatch'
    )

    check(
        d['gameType'] == 2
        and d['periodDescriptor']['periodType']
        in ('REG', 'OT', 'SO'),
        'Invalid game'
    )

    last = d['periodDescriptor']['periodType']
    seen = set()
    goals = [[0, 0] for _ in range(3)]
    xg = [[], []]
    sog = [0, 0]
    periods = set()
    attempts = [0, 0]

    for r in rows:
        check(
            r['shotID'] and r['shotID'] not in seen,
            'Duplicate or missing shotID'
        )

        seen.add(r['shotID'])

        check(
            (
                team(r['homeTeamCode']),
                team(r['awayTeamCode'])
            ) == (h, a),
            'Shot team mismatch'
        )

        p = int(r['period'])
        check(1 <= p <= 5, 'Invalid period')

        if p == 5:
            check(
                last == 'SO',
                'Unexpected shootout period'
            )
            continue

        if p == 4:
            check(
                last in ('OT', 'SO'),
                'Unexpected overtime'
            )

        t = team(r['teamCode'])
        check(t in (h, a), 'Unknown shooting team')

        i = int(t == a)
        event = r['event']
        g = int(r['goal'])
        v = float(r['xGoal'])

        check(
            event in ('SHOT', 'MISS', 'GOAL')
            and g == int(event == 'GOAL'),
            'Invalid shot event'
        )

        check(
            math.isfinite(v) and 0 <= v <= 1,
            'Invalid xGoal'
        )

        if event in ('SHOT', 'GOAL'):
            sog[i] += 1

        if p <= 3:
            periods.add(p)
            goals[p-1][i] += g
            xg[i].append(v)
            attempts[i] += 1

    check(
        periods == {1, 2, 3}
        and min(attempts) > 0,
        'Incomplete regulation periods'
    )

    check(
        goals == [
            result['periods'][str(i)]
            for i in (1, 2, 3)
        ],
        'Regulation goals mismatch'
    )

    check(
        [
            sum(g[0] for g in goals),
            sum(g[1] for g in goals)
        ] == [
            result['home_60'],
            result['away_60']
        ],
        'Regulation score mismatch'
    )

    check(
        sog == [
            d['homeTeam']['sog'],
            d['awayTeam']['sog']
        ],
        'Official shots on goal mismatch'
    )

    return dict(
        xg_home_60=round(math.fsum(xg[0]), 8),
        xg_away_60=round(math.fsum(xg[1]), 8),
        regulation_unblocked_attempts=attempts,
        full_game_sog=sog
    )

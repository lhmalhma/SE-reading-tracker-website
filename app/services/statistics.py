"""ReadingStatistics - personalised analytics for one reader.

All numbers are computed from the user's own Books and ReadingSessions, so every
account gets its own dashboard."""
from collections import Counter, defaultdict
from datetime import date, timedelta

from app.models import Book, ReadingSession
from app.domain.reading_status import ReadingStatus
from app.domain.text import split_authors

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


class ReadingStatistics:
    def __init__(self, user, today=None):
        self.user = user
        self.today = today or date.today()
        self.books = user.books.all()
        ids = [b.id for b in self.books]
        self.sessions = ReadingSession.query.filter(ReadingSession.book_id.in_(ids)).all() if ids else []

    # ---------- counts ----------
    def status_counts(self):
        c = Counter(b.status for b in self.books)
        return {s.value: c.get(s.value, 0) for s in ReadingStatus}

    @property
    def total_books(self):
        return len(self.books)

    def finished_books(self, year=None):
        return [b for b in self.books if b.status == ReadingStatus.FINISHED.value
                and b.finished_at and (year is None or b.finished_at.year == year)]

    def pages_read_total(self):
        return sum(s.pages for s in self.sessions)

    def minutes_total(self):
        return sum(s.minutes or 0 for s in self.sessions)

    # ---------- goal ----------
    def goal(self):
        target = self.user.yearly_goal or 24
        done = len(self.finished_books(self.today.year))
        day_of_year = self.today.timetuple().tm_yday
        expected = round(target * day_of_year / 365, 1)
        return {"target": target, "done": done, "percent": min(100, round(100 * done / target)) if target else 0,
                "expected": expected, "ahead": round(done - expected, 1), "year": self.today.year}

    # ---------- time series ----------
    def pages_per_month(self, year=None):
        year = year or self.today.year
        per = [0] * 12
        for s in self.sessions:
            if s.day.year == year:
                per[s.day.month - 1] += s.pages
        return list(zip(MONTHS, per))

    def books_finished_per_month(self, year=None):
        year = year or self.today.year
        per = [0] * 12
        for b in self.finished_books(year):
            per[b.finished_at.month - 1] += 1
        return list(zip(MONTHS, per))

    def daily_pages(self):
        d = defaultdict(int)
        for s in self.sessions:
            d[s.day] += s.pages
        return d

    def heatmap(self, weeks=20):
        """Grid of weeks x 7 days with intensity level 0-4 (GitHub-style)."""
        daily = self.daily_pages()
        end = self.today
        start = end - timedelta(days=end.weekday()) - timedelta(weeks=weeks - 1)
        grid = []
        for w in range(weeks):
            col = []
            for d in range(7):
                day = start + timedelta(weeks=w, days=d)
                pages = daily.get(day, 0)
                level = 0 if pages == 0 else 1 if pages < 15 else 2 if pages < 35 else 3 if pages < 60 else 4
                col.append({"day": day, "pages": pages, "level": level, "future": day > end})
            grid.append(col)
        return grid

    def streaks(self):
        days = sorted(d for d, p in self.daily_pages().items() if p > 0)
        if not days:
            return {"current": 0, "longest": 0, "active_days": 0}
        longest = run = 1
        for a, b in zip(days, days[1:]):
            run = run + 1 if (b - a).days == 1 else 1
            longest = max(longest, run)
        day_set, current, cursor = set(days), 0, self.today
        if cursor not in day_set:
            cursor -= timedelta(days=1)          # streak still alive if you read yesterday
        while cursor in day_set:
            current += 1
            cursor -= timedelta(days=1)
        return {"current": current, "longest": longest, "active_days": len(days)}

    def pace(self, window_days=30):
        since = self.today - timedelta(days=window_days)
        recent = [s for s in self.sessions if s.day > since]
        pages = sum(s.pages for s in recent)
        mins = sum(s.minutes or 0 for s in recent)
        return {"pages_per_day": round(pages / window_days, 1),
                "pages_per_hour": round(60 * pages / mins) if mins else None,
                "window": window_days}

    def weekday_profile(self):
        names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        per = [0] * 7
        for s in self.sessions:
            per[s.day.weekday()] += s.pages
        return list(zip(names, per))

    # ---------- composition ----------
    def category_breakdown(self, only_read=False):
        books = [b for b in self.books if not only_read or b.status in ("finished", "reading")]
        return Counter(b.category or "General" for b in books).most_common()

    def language_breakdown(self):
        return Counter(b.language or "Unknown" for b in self.books).most_common()

    def rating_distribution(self):
        c = Counter(b.rating for b in self.books if b.rating)
        return [(r, c.get(r, 0)) for r in range(5, 0, -1)]

    def average_rating(self):
        rated = [b.rating for b in self.books if b.rating]
        return round(sum(rated) / len(rated), 2) if rated else None

    def top_authors(self, n=6):
        c = Counter()
        for b in self.books:
            for a in split_authors(b.authors):
                c[a] += 1
        return [(a, k) for a, k in c.most_common(n) if k > 1] or c.most_common(min(n, 3))

    def top_rated(self, n=5):
        return sorted([b for b in self.books if b.rating], key=lambda b: (-b.rating, b.title))[:n]

    def favourite_category_by_rating(self):
        scores = defaultdict(list)
        for b in self.books:
            if b.rating:
                scores[b.category].append(b.rating)
        if not scores:
            return None
        cat, vals = max(scores.items(), key=lambda kv: (sum(kv[1]) / len(kv[1]), len(kv[1])))
        return cat, round(sum(vals) / len(vals), 1)

    # ---------- forecasting ----------
    def eta_for(self, book):
        """Estimated finish date for a book in progress, based on recent pace."""
        if book.status != ReadingStatus.READING.value or not book.page_count:
            return None
        own = [s for s in book.sessions if s.day > self.today - timedelta(days=21)]
        per_day = (sum(s.pages for s in own) / 21) if own else self.pace()["pages_per_day"]
        if per_day <= 0:
            return None
        remaining = book.page_count - (book.current_page or 0)
        return self.today + timedelta(days=max(1, round(remaining / per_day)))

    def average_days_to_finish(self):
        spans = [(b.finished_at - b.started_at).days for b in self.finished_books()
                 if b.started_at and b.finished_at and b.finished_at >= b.started_at]
        return round(sum(spans) / len(spans), 1) if spans else None

    # ---------- insights ----------
    def reader_profile(self):
        """A friendly 'reading personality' derived from the numbers."""
        cats = self.category_breakdown(only_read=True) or self.category_breakdown()
        top = cats[0][0] if cats else "General"
        titles = {
            "Psychology": ("The Mind Explorer", "You are drawn to how people think, feel and heal."),
            "Economics": ("The System Thinker", "You like to understand how societies create and share wealth."),
            "History": ("The Time Traveller", "You read the past to make sense of the present."),
            "Philosophy": ("The Big-Question Seeker", "You enjoy wrestling with ideas about life and truth."),
            "Literature": ("The Story Lover", "You live many lives through novels and stories."),
            "Finance": ("The Market Watcher", "You are curious about money, risk and markets."),
            "Ecology": ("The Earth Keeper", "You care about nature and the planet's future."),
            "Spiritualism": ("The Quiet Soul", "You read to find calm and meaning."),
        }
        name, desc = titles.get(top, ("The Curious Generalist", "You read a bit of everything."))
        langs = dict(self.language_breakdown())
        bilingual = len([l for l, n in langs.items() if n >= 3]) >= 2
        return {"name": name, "description": desc, "top_category": top, "bilingual": bilingual}

    def insights(self):
        out = []
        g = self.goal()
        if g["ahead"] >= 0:
            out.append(f"You are {g['ahead']} books ahead of your {g['year']} goal pace. Keep going!")
        else:
            out.append(f"You are {abs(g['ahead'])} books behind your goal pace - one short book could close the gap.")
        wd = max(self.weekday_profile(), key=lambda x: x[1])
        if wd[1]:
            out.append(f"{wd[0]} is your strongest reading day.")
        fav = self.favourite_category_by_rating()
        if fav:
            out.append(f"Your highest-rated subject is {fav[0]} (average {fav[1]} ★).")
        avg = self.average_days_to_finish()
        if avg:
            out.append(f"On average you finish a book in {avg} days.")
        backlog = self.status_counts()["want_to_read"]
        if backlog and self.pace()["pages_per_day"]:
            years = backlog * 280 / max(1, self.pace()["pages_per_day"]) / 365
            out.append(f"Your to-read shelf ({backlog} books) would take about {years:.1f} years at your current pace.")
        return out

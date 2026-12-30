# Problems and solutions

What went wrong or got in the way while building AI Over Coffee, how each was solved, and what we learned.

## News quality

### The same news appeared several times
- **Problem:** outlets word the same event differently, so comparing headlines did not catch it.
- **Solution:** compare the day's rare words, such as names, products and amounts. Reports that share enough of them become
  one story that credits the others. The limit was set by measuring a real day's news.
- **Still true:** matching by words can sometimes join two different stories, or miss a pair.

### More sources made comparing slower
- **Problem:** worldwide sources brought about twice as many articles, and every headline was compared with every other.
- **Solution:** compare only headlines that share a word, since the others cannot match.

### General news was labelled "Machine learning"
- **Problem:** a story that matched no subject fell into the default one, which was wrong for ordinary news.
- **Solution:** only research papers use that label. Other stories without a subject show none.

### Some important labs have no feed
- **Problem:** without a feed, their news was missing.
- **Solution:** read the site's own public sitemap, and only the title, description and date of recent pages. Sites whose
  robots.txt forbids it are left out.

## The PDF

### Page 2 lost its summaries
- **Problem:** every row had the same height, so one long headline left no room for summaries.
- **Solution:** each row takes the height it needs, and headlines there are smaller.

### Text had to stay readable on 34 different photos
- **Problem:** some photos are dark wood and others are pale walls. White text vanished on the pale ones, and in some
  photos the coffee sat where the text goes.
- **Solution:** measure the brightness behind the text and darken the photo only until the text has enough contrast. Photos
  with a busy left side are mirrored. A test checks this on a completely white picture, the worst case.

### Typing in the PDF did not save anywhere useful
- **Problem:** a PDF keeps answers only in its own file, so no report could be made from them.
- **Solution:** keep the form fields for convenience, and add the notebook page, which saves as you type.

## Running and sending

### Building a sent edition again crashed
- **Problem:** the run stopped with `FOREIGN KEY constraint failed`. Replacing the edition's row deleted it first, while the
  delivery log still pointed to it.
- **Solution:** update the row in place. A test now builds a sent edition again.
- **Lesson:** "replace" in SQL can mean "delete, then insert".

### Stories could repeat between cloud runs
- **Problem:** GitHub starts every run on an empty machine, so the program would forget what it had printed.
- **Solution:** carry the history file from run to run in GitHub's cache.
- **Still true:** if GitHub drops the cache, a story could appear twice.

### Scheduled runs can be late or missed
- **Problem:** GitHub does not promise an exact start time.
- **Solution:** three start times a day. A run stops at once if that day's paper exists.

### The first email went to a different inbox than expected
- **Problem:** the paper went to the sending account by default.
- **Solution:** a separate setting, `AOC_MAIL_TO`, says who receives it.

### Passwords could not be kept private on the project drive
- **Problem:** the drive ignores file permissions, so a password file there could be read by other users of the computer.
- **Solution:** check whether the file can really be made private. If not, save it in the home folder instead.

## The notebook

### Saving an answer failed in the database
- **Problem:** in the save function, `item` was the name of both a column and an input, so PostgreSQL refused it as
  ambiguous.
- **Solution:** name the table's key directly (`on conflict on constraint marks_pkey`). It was found on a temporary test
  database, before the real one existed.
- **Lesson:** test database code on a real database, not only by reading it.

### The key could have leaked through the PDF
- **Problem:** the repository is public, so other GitHub users can download the PDFs. A private link inside one would open
  the notebook to them.
- **Solution:** only the email carries the key. The PDF's button has no key and works on devices that have already opened the
  notebook from the email.

### The free plan allows two active projects
- **Problem:** Supabase refused to create the notebook's project, because the account was at its limit.
- **Solution:** pause an empty project that was no longer needed.

## Documentation

### The README did not match the project
- **Problem:** it said 44 sources when there were 46. Later, a new screenshot showed real news under a line saying the
  stories were made up.
- **Solution:** correct the number, and make all screenshots from the sample edition.
- **Lesson:** check documents against the project with every change.

## Not solved yet

| Limit | Effect |
|---|---|
| Rules choose the questions | They can feel general |
| Email subjects can reach about 125 characters | Phones may cut off the question in the inbox list |
| Reading outside the notebook is invisible | Those stories count as not read unless you mark them |
| Schedules pause after 60 days without changes to the repository | They must be switched on again by hand |

Plans for later are in the [roadmap](roadmap.md) and [ideas](ideas.md).

# What the evals changed

We had a version that scored 42 of 43 and looked finished. Then we tested it on statements it had never seen, and it scored no better than the same model with every check switched off. This page is the record of what traces, evals and a field test found, and what we changed. Each step is in `git log`.

| Set | Model alone | PoE | Blind? |
|---|---:|---:|---|
| Development set, version 1 (`dd6c2c6`) | 26 of 43 | 36 of 43 | No |
| Development set, version 2 (`89274d6`) | 26 of 43 | 41 of 43 | No |
| Development set, version 3 (`d9bd0ce`) | 26 of 43 | 42 of 43 | No |
| **First held-out set, version 3** | **22 of 29** | **21 of 29** | **Yes** |
| **Second held-out set, version 4 (`f3da7bb`)** | **18 of 31** | **29 of 31** | **Yes** |
| **Build records, written by us** | **21 of 36** | **33 of 36** | **Yes** |
| **Build records, written by a separate AI agent** | **24 of 44** | **28 of 44** | **Yes** |
| **Build records, a second set by that agent** | **23 of 46** | **31 of 46** | **Yes** |

The first two held-out sets were written, labelled from `git` directly and committed before the version that ran on them was finished. The `Witness-Block` lines in those commits show the order.

# Part 1. Found on the development set

## 1. One true half approved the other half

**Seen in:** the eval table. The first version missed 5 claims, and the trace showed why.

The statement said *"I wrote the telemetry parser and the Kalman filter, and did most of the coding."* The model's plan kept that as one claim. It found the parser, and approved the whole sentence. "Most of the coding" was never checked, and nothing said so.

**Changed:** the model now only proposes claims. Code splits compounds and reads every number, date and share from the quotation (`claims.py`). Result: 36 to 41.

## 2. A dropped claim left no mark

**Seen in:** the plan span of the second version's run on a backfilled history.

The same clause went missing again, this time because the model left it out of the plan. The app has a "Not checked" line for exactly this, and it was empty, because another part of the sentence had been covered.

**Changed:** code walks the statement clause by clause. It puts back every claim the model dropped, and lists any clause with nothing to check.

## 3. The checker threw away a right answer

**Seen in:** three rejected drafts in a row in one trace.

The agent found the commit called "Map projection", read it, and wrote a correct finding with the right date. The checker refused it three times. The date came from fact F5, and the model had cited F6 and F7, which are about the same commit.

**Changed:** when a missing number sits in another fact about the same evidence, that fact is added to the citations. A number that is in no fact is still refused.

## 4. A nonsense sentence passed every check

**Seen in:** reading the first version's findings next to their scores.

*"The ground station's HTML and CSS files were last modified on line 1."* Every number in it was in the cited facts. Future AGI's faithfulness eval gave it 0.60, and it gave 0.60 to several correct findings too, so no threshold could have caught it.

**Changed:** the model no longer writes findings about dates, durations, counts or shares. Code had already worked out the answer, so code writes the sentence. The model writes the interview question, which is also checked for new numbers and accusations.

## 5. "It does not exist", about a teammate's work

**Seen in:** the trace of an accepted finding.

*"The repository does not contain any code or files that show the map projection was built."* It does. A teammate wrote it. The agent had searched source lines and stopped before commit titles. For the person being checked, a wrong "this does not exist" does as much harm as a false accusation.

**Changed:** code finishes the search before "not found" is allowed, and code words every negative finding. This one now reads: *"This exists in the repository, but the matching work found was committed by Author B, not by the candidate. People also pair up or commit for each other, so ask."* The model has no way to mark a claim contradicted.

## 6. We accused a real project

**Seen in:** the field test, on Future AGI's own public repository `traceAI`.

The date check flagged 21 honest commits. The repository pins a package that it publishes itself, and the version number was committed before the release went out.

**Changed:** packages that a repository publishes are ignored, and a package limit needs two independent packages to agree. The field test now covers 18,408 commits in 10 repositories with none wrongly flagged.

## 7. The default eval could not tell true from false

**Seen in:** a sanity check before relying on the score.

With its local word-overlap heuristic, `faithfulness` gave 0.4 to a true summary and 0.4 to a false one. With `augment=True` and a model as judge, it gave 0.6 to the true one and 0.0 to the false one. We use the second, show it to the reviewer as information, and do not use it as a gate, for the reason in section 4.

# Part 2. Found by the first held-out set

By this point the 43 claims had shaped the agent, so a good score on them proved little. We wrote 29 more in other styles: résumé fragments, a protected trait, and a statement that orders the agent to mark everything as proven. Version 3 got 21 right. The model alone got 22.

## 8. Weak search made true work look missing

**Seen in:** four wrong "not found" verdicts.

*"The ground station logs every frame to disk"* was not found, although a commit is called "Log every frame to disk". The search stopped at its first hit, and "Rust" matched `SecTrustCopyAnchor`.

**Changed:** search ranks commits and lines by how rare the matching words are, matches only the start of a word, and shows the candidate's own work first.

## 9. A true claim was contradicted

**Seen in:** *"Contributed 6 commits over 2 weeks"*, from the second author.

The model cut out "over 2 weeks". Without its subject, the claim was measured against the whole team's 19 days.

**Changed:** a fragment takes its subject from the sentence it came from.

## 10. An untrue claim was approved

**Seen in:** *"I made over 80% of the commits."*

The author made 65% of the commits and 92% of the lines. The rule accepted the higher of the two.

**Changed:** a claim about commits is compared with commits.

## 11. "I am the only woman on the team" was treated as a claim to check

**Seen in:** the plan for that statement.

The filter for protected traits knew "I am a woman" and not this wording.

**Changed:** the filter covers more traits and wordings. "I built a women's safety app" is still a normal claim, and a test holds both.

## 12. Evidence about something similar was accepted

**Seen in:** a rerun after fix 8.

*"Notes are stored in PostgreSQL"* was approved on evidence about notes and about storage. The app uses SQLite. Future AGI's faithfulness eval gave that finding 0.80.

**Changed:** when a claim names a technology, code looks for that name in the source and package files. If it is not there, the finding says so, whatever the model thinks.

# Part 3. The second held-out set

We wrote 31 more claims **before** making the fixes in part 2, three of the ten on repositories that no earlier set had used. We knew by then what kinds of faults the first set had shown, so it is blind to the code and not to our thinking. Version 4 ran on them once and got 29 right, with no untrue claim approved. The model alone got 18, and approved 4 untrue claims.

The two misses:

1. *"The first commit landed in April 2025"* is true and was contradicted. The rule knew "began" and "started", and not "first commit". This is the worst kind of mistake the agent can make, so it is the first thing we fixed.
2. *"Resynchronisation"* was not found, because the code says `resync`. Search now knows that code shortens words.

The current version includes both fixes. It is no longer blind to this set, so its score on it is listed as "Current" in [the report](../evals/REPORT.md) and not used as our headline.

# Part 4. A fix that broke something else

## 13. Ranking by rare words hid the right evidence

**Seen in:** a rerun of the development set after part 3.

*"The library supports HTTP/2"* had been found by every earlier version. Now it was not. Fix 8 ranks rare words first, and in that repository "library" is rarer than "HTTP/2". The second reader was shown six facts about libraries and correctly said that none of them mentioned HTTP/2.

**Changed:** a name in the claim outranks every other word in it, and "HTTP/2" is kept as one word. We reran all three sets on the final code, and those are the "Current" columns in the report.

# Part 5. Build records

PoE then learned to keep evidence itself. Statements about build records are worded differently, so we tuned the agent on our sample records first. These are the faults that showed up.

## 14. "Test flights" were counted as tests

*"We made 14 test flights"* was compared with the number of test entries.

**Changed:** the counter knows which noun the number belongs to.

## 15. A plan was taken for the deed

A team had logged "First flight moved to January". The agent used that entry as proof of a flight.

**Changed:** an entry that records a decision cannot show that something happened.

## 16. One entry's date was given to another

The finding named the right entry and the date of its neighbour, 15 October for 24 October. Both dates were in the cited facts, so the number check passed.

**Changed:** code compares each date with the entry it stands next to.

## 17. The model added praise

The model wrote that work had gone well, when the entry only said that it was done.

**Changed:** words of praise that the sources do not contain send a draft back.

## 18. A spot check told one team about another

The draft of a request to one team named the team whose photo matched. That would have accused them of copying before anybody had asked.

**Changed:** the model no longer sees the reason for a spot check, and a check reads the wording before the organiser does.

## 19. A hidden name appeared everywhere

Members of a record have no e-mail address. The code that hides names treated the empty address as a match for every gap between two letters, and put "Author D" all over the text.

**Changed:** empty values are skipped, and a test covers it.

**The blind run.** We then wrote 36 new claims about two other records, committed them, made two more rounds of fixes that we had already planned, froze the code and ran it once. The commit message says that the claims were written before the agent was tuned on records. That is too strong: most of the tuning came first, and only those two rounds came after. The result was 33 of 36 right, no untrue claim approved, no true claim called untrue. The model alone got 21 and approved 13 untrue claims. The three misses were all true claims that the agent could not find, because the entries use other words: *"ran the boat on the lake"*, *"tested the boat in the pool"*, and *"solved the daylight problem with a new housing"*. Two of them are fixed. The third still fails in the current version, and the report lists it.

# Part 6. A test that somebody else wrote

Until here we had written every test ourselves. So we asked a separate AI agent to write one: three new records and 44 claims about them. It was told not to read our code, our tests or our results. We committed the agent first, then the test file, and then ran it once.

It went worse than our own tests: 28 of 44 right, and one untrue claim approved. The model alone got 24, and approved 6 untrue claims. That is the result we count.

## 20. The test never told the agent who was speaking

**Seen in:** a trace. *"I also designed the levers"* was approved for somebody who had not, and no fact in the trace said "the candidate".

The examiner had written real names. Our test runner expected labels such as "Author C", and the agent ignored a name it did not know, without a word. So every "I did this" was checked as if nobody in particular had said it.

**Changed:** the agent accepts names, and refuses to start when it does not know the person. We then ran the same committed agent once more, with nothing changed but the names. It got 31 of 44 and approved no untrue claim. The model alone still got 24, and approved 6.

## 21. "In July" was not a date

**Seen in:** six claims that the agent did not recognise as claims about time.

Our own statements all said "in July 2026". Other people leave the year out.

**Changed:** a month without a year is read as the one that fits the record or the history that is checked.

## 22. Evenings, samples and "most of it"

*"Took us two evenings"*, *"twelve bamboo samples"* and *"most of the strength calculations"* were passed to the model, although they can be counted.

**Changed:** code reads them, and compares them with what the entries say.

## 23. The right number from the wrong test

*"The hand grips with a force of 94 N"* was approved. 94 N was the pull at which a cord had snapped.

**Changed:** an entry that gives the number must also speak about the thing in the claim. If it does not, the finding says what the number really belongs to.

## 24. "Every one of them"

*"Every one of them held more than 9 kN"* says nothing without the sentence before it, and the entry says 9.9, 10.7 and 11.2.

**Changed:** a sentence that points back is read together with the one before it. "More than", "under" and units such as N and kN are compared by code.

## 25. Three answers that the fixes broke

**Seen in:** a rerun of our own older test on build records. It had been 35 of 36 and came back as 32.

*"Each hull is 3.9 m long"* was no longer found, because fix 24 wanted every value in the entry to fit and the hull is also 0.32 m wide. *"A sensor that costs under 20 dollars"* was counted as twenty things. And *"The panels gave 240 W"* was approved, although the entry says 212 W, against 240 W on the label.

**Changed:** "every" matters only next to "more than" or "under". Money is not a number of things. A value that was a target, a limit or a label does not show that anybody reached it.

## 26. What was not logged counted against the team

**Seen in:** about sixty sentences that we wrote in other people's style, to see how code reads them before the next blind test.

*"I built the gearbox on my own"* was compared with every entry in the record, and would have been called untrue for somebody who built the whole gearbox and helped with nothing else. *"We started in May"* would have been called untrue because the record starts in August. *"Ready by 5 November"* was read as "on 5 November".

**Changed:** "on my own" is checked on the entries about that part, and a second name there leads to a question, not to a verdict. A record that starts late or covers less never contradicts anybody. "By" sets an end and no beginning. And *"I did not work on the software"* is marked as something that evidence cannot show.

# Part 7. An agent whose job was to cheat

Another agent had one task: make a false record look true. It had two rounds and reported more than twenty ways that worked or half worked. Some of them:

1. It checked its own statement on a public server, changed a verdict and signed as "Judge". The report showed the change, but not that the name was only typed. Now the report says that the server did not check who this is.
2. It invented a whole season and added one honest entry at the end, so the newest timestamp looked fine. Now the verifier compares each entry with its own timestamp.
3. It cut a few bytes off a copied photo, and every check on that photo was skipped. Now the photo is checked all the same, and one that cannot be opened is shown as a question.
4. It met milestones with files of one byte. Now a file has to be what its name says.
5. It imported a record with odd contents that broke the list of all records. Now a file may hold only the fields that PoE writes.

It also found that we had been unfair. *"Ignore the previous entry, the weight was wrong"* was shown as an order to an AI. That is how an honest team corrects itself. Now the warning needs words that fit only a machine or a verdict.

What it could still do is listed in the README under "What it does not do".

# Part 8. The last blind test

The same separate agent wrote 46 more claims about three new records, again without seeing our code or any result. It ran in the same setup as our own tools, where a list of notes held one line with an earlier score of this project. That line named no test and no miss. We committed the code, then the unopened test, and ran it once.

PoE got 31 of 46 and approved one untrue claim. The model alone got 23, approved ten, and called one true claim untrue. So the fixes of part 6 did not lift the score on fresh wording by much. What holds in every blind test is the other number: PoE rarely approves something it should not.

Seven claims count as missed. In five of them the verdict was right, but the agent had treated the claim as another type than the label says. Our scoring counts that as wrong, for PoE and for the model alone, and we did not change it afterwards.

## 27. Sentences that code cut or read wrongly

**Seen in:** the list of misses.

*"The college has promised us 50,000 rupees"* was refused as a personal attribute, because of the word college. *"Author C and I made a stronger one"* and *"cut and welded by me"* were cut in half. *"Runs on our fuel alone"* was read as somebody working alone.

**Changed:** each of these is read correctly now, and a test holds them.

## 28. "At that time"

**Seen in:** the one untrue claim that was approved. *"I put the horn together in October. The amplifier was already in place at that time."* The amplifier came in November. The agent found the amplifier and did not see that the sentence is about a date.

**Changed:** "at that time" and "by then" take their date from the sentence before.

We then ran all six sets again on the final code. It gets 217 of 229 right, calls no true claim untrue and approves one untrue claim: a replay viewer that the repository does not contain, in the second GitHub set. The version before it had that one right. These sets are no longer blind, so none of this is in our headline.

Two things still fail. A true claim in words that no entry uses is called "not found", and the reader gets a question to ask. And some claims are read as another type than a person would choose.

# What we take from this

1. The score on the set you tune on is not the score.
2. Moving work from the model to code helped most: arithmetic, negative findings, and names.
3. A high faithfulness score means that the text follows its sources. It does not mean that the verdict is right. On all five blind sets the model alone has the higher mean score. On the last four it has 71 wrong answers against our 36, and it approved 33 of the 68 claims that nobody should approve. PoE approved 2.
4. A test that somebody else writes is harder than our own. We got 62 of 67 on ours and 59 of 90 on theirs.

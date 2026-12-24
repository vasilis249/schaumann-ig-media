# Reels @agrinerra

- `reels/` τα βίντεο, `covers/` τα εξώφυλλα, `captions/` οι λεζάντες (ίδιο όνομα αρχείου)
- `queue.json` η σειρά που ανεβαίνουν (αλλάζεις τη σειρά αλλάζοντας το αρχείο)
- `log.json` όσα ανέβηκαν, με τον σύνδεσμο
- `publish_reel.py` έλεγχος του επόμενου· με `--publish` ανεβάζει ένα, το πολύ ένα τη μέρα

Μόνο τα απαραίτητα, χωρίς όλα τα βίντεο:

    git clone -q --filter=blob:none --sparse --single-branch -b reels https://github.com/vasilis249/schaumann-ig-media /home/user/ig-reels
    cd /home/user/ig-reels && git sparse-checkout set captions && python3 publish_reel.py

Όποιος κλωνοποιεί το repo για τα posts: `git clone --single-branch -b main …`, ώστε να μην κατεβάζει τα βίντεο.
Φωτογραφίες: USDA Agricultural Research Service, όπου αναφέρεται στη λεζάντα.

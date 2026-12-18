# Τεστ συνδυασμών / combination tests

1. `bash make_media.sh /tmp/matrix/media` — φτιάχνει 43 αρχεία μεταγλώττισης και 16 βίντεο (8 δευτ., με «μπιπ» στα 2 και 6 δευτ.).
2. `python run_matrix.py src /tmp/matrix/media /tmp/matrix/out [φίλτρο]` — πραγματικές εξαγωγές
   (κάθε βίντεο, κάθε μεταγλώττιση, κάθε codec, MP4/MKV, offset / fps / ταχύτητα / κοψίματα / κράτηση αρχικού ήχου /
   επανακωδικοποίηση βίντεο). Ελέγχει codec, κανάλια, κομμάτια, υπότιτλους και πού ακούγεται το μπιπ (±25 ms).
3. `python run_files.py src /tmp/matrix/media` — κάθε αρχείο: ανάγνωση, κυματομορφή, προεπισκόπηση
   (σκέτη / με κόψιμο / με ταχύτητα), άνοιγμα στο παράθυρο, ανίχνευση μαύρων οθονών.

Run from the repository root. Needs ffmpeg/ffprobe (with libx264, libx265, libvpx, libmp3lame, libopus, libvorbis), PySide6, numpy.

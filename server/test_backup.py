from pathlib import Path
import tempfile
import sqlite3
import unittest
import backup
from contextlib import closing

class BackupTests(unittest.TestCase):
    def test_snapshot_is_independent_and_restorable_and_retention_is_scoped(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); music=root/'music'; music.mkdir(); dest=root/'backups'
            audio=music/'sample.mp3'; audio.write_bytes(b'original')
            with closing(sqlite3.connect(music/'.accounts.sqlite3')) as db:
                db.execute('CREATE TABLE test(value TEXT)'); db.execute("INSERT INTO test VALUES ('account')")
                db.commit()
            first=Path(backup.snapshot(music,dest,2)['snapshot'])
            second=Path(backup.snapshot(music,dest,2)['snapshot'])
            audio.write_bytes(b'changed')
            self.assertEqual((first/'music/sample.mp3').read_bytes(),b'original')
            self.assertEqual((second/'music/sample.mp3').read_bytes(),b'original')
            unrelated=dest/'keep-me'; unrelated.mkdir(); (unrelated/'note').write_text('keep')
            third=Path(backup.snapshot(music,dest,2)['snapshot'])
            self.assertFalse(first.exists()); self.assertTrue(second.exists()); self.assertTrue(unrelated.exists())
            self.assertEqual((third/'music/sample.mp3').read_bytes(),b'changed')
            with closing(sqlite3.connect(third/'accounts.sqlite3')) as db:
                self.assertEqual(db.execute('SELECT value FROM test').fetchone()[0], 'account')
            with self.assertRaises(ValueError): backup.snapshot(music,music/'bad')

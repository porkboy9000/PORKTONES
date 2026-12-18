import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from base64 import b64encode
import struct
from engine import scan, qualifies

class Checks(unittest.TestCase):
    def test_limits(self):
        self.assertTrue(qualifies(.02, .00001, -.15, .9))
        for values in [(.25,0,0,.5),(.1,.001,0,.5),(.1,0,-3,.5),(.1,0,0,1)]:
            self.assertFalse(qualifies(*values))

    def test_scan(self):
        state = b'VstW{"ProfileName":"Test","ProfilePack":"Artist"}'
        payload = b64encode(bytes(60)+struct.pack('<II',len(state),1)+state).decode()
        fx = ('      BYPASS 0 0 0\n      <VST "STL ToneHub.vst3"\n'
              f'        {payload}\n      >\n')
        with TemporaryDirectory() as folder:
            project = Path(folder)/'example.rpp'
            project.write_text('  <TRACK 1\n    NAME Guitar\n'+fx+fx.replace('BYPASS 0','BYPASS 1'))
            [(key, fields, data)] = scan(project)
            self.assertEqual(fields[:3], ['Guitar','Artist','Test'])
            self.assertEqual(data,state)

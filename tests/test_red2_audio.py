"""Original voice assets and event routing integration checks."""
import os
import unittest
os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
import pygame
from yr_audio import ROOT,UnitAudio

class AudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.mixer.init();cls.audio=UnitAudio()
    def test_every_wav_decodes_and_has_event_mapping(self):
        files=set(ROOT.rglob('*.wav'))
        self.assertEqual(len(files),942)
        indexed={path for paths in self.audio.index.values() for path in paths}
        self.assertEqual(files,indexed)
        for path in files:self.assertGreater(pygame.mixer.Sound(str(path)).get_length(),0)
    def test_each_faction_and_gi_have_order_voices(self):
        for faction,kind in [('盟军','infantry'),('苏军','infantry'),('尤里','initiate'),('尤里','lasher')]:
            for event in ('select','move','attack'):
                self.assertTrue(self.audio.choices(faction,kind,event),(faction,kind,event))
    def test_mute_and_cooldown(self):
        audio=UnitAudio();audio.muted=True
        self.assertFalse(audio.play('盟军','tank','select',force=True))
        audio.muted=False
        self.assertTrue(audio.play('盟军','tank','select',force=True))
        self.assertFalse(audio.play('苏军','tank','move'))
        audio.voice_channel.stop()

if __name__=='__main__':unittest.main()

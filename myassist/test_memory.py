import os
from unittest.mock import patch, Mock
from types import SimpleNamespace
from django.test import SimpleTestCase
from . import demo


@patch.dict(os.environ, WHISPER_DEVICE='cuda', WHISPER_BEAM='5')
class MemoryTests(SimpleTestCase):
    def setUp(self):
        self.addCleanup(setattr, demo, '_cpu_fallback', demo._cpu_fallback)
        demo._cpu_fallback = False

    @patch.object(demo, 'engine')
    def test_lazy_generation_oom(self, engine):
        def fail():
            yield SimpleNamespace(text='partial')
            raise RuntimeError('CUDA failed with error out of memory')
        call = engine.return_value.transcribe
        call.side_effect = [(fail(), None), ([SimpleNamespace(text='ok')], None)]
        self.assertEqual(demo._run_whisper('clip.wav'), 'ok')
        self.assertTrue(demo._cpu_fallback)
        engine.cache_clear.assert_called_once()
        self.assertEqual(call.call_args.kwargs['beam_size'], 1)

    @patch.object(demo, 'engine', side_effect=RuntimeError('missing cuBLAS'))
    def test_other_errors(self, engine):
        with self.assertRaisesRegex(RuntimeError, 'cuBLAS'):
            demo._run_whisper('clip.wav')
        self.assertFalse(demo._cpu_fallback)

    def test_device_selection(self):
        demo.engine.cache_clear()
        self.addCleanup(demo.engine.cache_clear)
        factory = Mock()
        factory.side_effect = [RuntimeError('CUDA out of memory'), SimpleNamespace(
            transcribe=lambda *args, **kwargs: ([SimpleNamespace(text='ok')], None))]
        with patch.dict('sys.modules', faster_whisper=SimpleNamespace(WhisperModel=factory)):
            self.assertEqual(demo._run_whisper('clip.wav'), 'ok')
            self.assertEqual(factory.call_args.kwargs, dict(device='cpu', compute_type='int8'))

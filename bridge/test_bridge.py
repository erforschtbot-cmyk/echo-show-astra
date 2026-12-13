"""Offline: no Gateway, microphone or hardware required."""
import unittest
from unittest.mock import patch
import audio, device_tools as d

class Bridge(unittest.TestCase):
    def test_audio(self):
        audio.put('test','a',b'pcm')
        self.assertIsNone(audio.take('test','b'))
        self.assertIsNone(audio.take('test','a'))
        audio.put('test','a',b'pcm')
        self.assertEqual(audio.take('test','a'),b'pcm')
        self.assertIsNone(audio.take('test','a'))

    def test_tools(self):
        d.pending=None
        data={'tools':[{'type':'function','function':{'name':'list_alarms','parameters':{'type':'object','properties':{}}}}]}
        call={'id':'abc','type':'function','function':{'name':'echo_list_alarms','arguments':'{}'}}
        with patch.object(d.voice_session,'call',return_value={'choices':[{'message':{'role':'assistant','tool_calls':[call]}}]}) as start:
            d.route(None,b'pcm','Test',data)
            self.assertEqual(start.call_args.args[-1][0]['function']['name'],'echo_list_alarms')
            self.assertEqual(call['function']['name'],'list_alarms')
        data['messages']=[{'role':'tool','tool_call_id':'wrong','name':'list_alarms','content':'none'}]
        with patch.object(d.voice_session,'request',return_value={'choices':[{'message':{'content':'OK'}}]}) as finish:
            with self.assertRaises(ValueError):d.route(None,None,'',data)
            data['messages'][0]['tool_call_id']='abc'
            d.route(None,None,'',data)
            with self.assertRaises(ValueError):d.route(None,None,'',data)
            finish.assert_called_once()
            self.assertEqual(finish.call_args.args[1][-1]['name'],'echo_list_alarms')

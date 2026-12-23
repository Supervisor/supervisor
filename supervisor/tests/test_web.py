import unittest

from supervisor.tests.base import DummySupervisor
from supervisor.tests.base import DummyRequest

class DeferredWebProducerTests(unittest.TestCase):
    def _getTargetClass(self):
        from supervisor.web import DeferredWebProducer
        return DeferredWebProducer

    def _makeOne(self, request, callback):
        producer = self._getTargetClass()(request, callback)
        return producer

    def test_ctor(self):
        request = DummyRequest('/index.html', [], '', '')
        callback = lambda *x: None
        callback.delay = 1
        producer = self._makeOne(request, callback)
        self.assertEqual(producer.callback, callback)
        self.assertEqual(producer.request, request)
        self.assertEqual(producer.finished, False)
        self.assertEqual(producer.delay, 1)

    def test_more_not_done_yet(self):
        request = DummyRequest('/index.html', [], '', '')
        from supervisor.http import NOT_DONE_YET
        callback = lambda *x: NOT_DONE_YET
        callback.delay = 1
        producer = self._makeOne(request, callback)
        self.assertEqual(producer.more(), NOT_DONE_YET)

    def test_more_finished(self):
        request = DummyRequest('/index.html', [], '', '')
        callback = lambda *x: 'done'
        callback.delay = 1
        producer = self._makeOne(request, callback)
        self.assertEqual(producer.more(), None)
        self.assertTrue(producer.finished)
        self.assertEqual(producer.more(), '')

    def test_more_exception_caught(self):
        request = DummyRequest('/index.html', [], '', '')
        def callback(*arg):
            raise ValueError('foo')
        callback.delay = 1
        producer = self._makeOne(request, callback)
        self.assertEqual(producer.more(), None)
        logdata = request.channel.server.logger.logged
        self.assertEqual(len(logdata), 1)
        logged = logdata[0]
        self.assertEqual(logged[0], 'Web interface error')
        self.assertTrue(logged[1].startswith('Traceback'), logged[1])
        self.assertEqual(producer.finished, True)
        self.assertEqual(request._error, 500)

    def test_sendresponse_redirect(self):
        request = DummyRequest('/index.html', [], '', '')
        callback = lambda *arg: None
        callback.delay = 1
        producer = self._makeOne(request, callback)
        response = {'headers': {'Location':'abc'}}
        result = producer.sendresponse(response)
        self.assertEqual(result, None)
        self.assertEqual(request._error, 301)
        self.assertEqual(request.headers['Content-Type'], 'text/plain')
        self.assertEqual(request.headers['Content-Length'], 0)

    def test_sendresponse_withbody_and_content_type(self):
        request = DummyRequest('/index.html', [], '', '')
        callback = lambda *arg: None
        callback.delay = 1
        producer = self._makeOne(request, callback)
        response = {'body': 'abc', 'headers':{'Content-Type':'text/html'}}
        result = producer.sendresponse(response)
        self.assertEqual(result, None)
        self.assertEqual(request.headers['Content-Type'], 'text/html')
        self.assertEqual(request.headers['Content-Length'], 3)
        self.assertEqual(request.producers[0], 'abc')

class UIHandlerTests(unittest.TestCase):
    def _getTargetClass(self):
        from supervisor.web import supervisor_ui_handler
        return supervisor_ui_handler

    def _makeOne(self):
        supervisord = DummySupervisor()
        handler = self._getTargetClass()(supervisord)
        return handler

    def test_handle_request_get_action_rejected(self):
        request = DummyRequest('/index.html', [], '?action=stopall', '',
                               {'PATH_INFO': '/index.html'})
        handler = self._makeOne()
        handler.handle_request(request)
        self.assertEqual(request._error, 405)
        self.assertEqual(request.headers.get('Allow'), 'POST')
        self.assertTrue(request.channel.producer is None)

    def test_handle_request_post_cross_origin_rejected(self):
        for headers in (
            ['Origin: http://evil.example', 'Host: localhost:9001'],
            ['Sec-Fetch-Site: cross-site', 'Host: localhost:9001'],
            ['Origin: http://localhost:9002', 'Host: localhost:9001'],
        ):
            request = DummyRequest('/index.html', [], '', '',
                                   {'PATH_INFO': '/index.html'})
            request.command = 'POST'
            request.header = [
                'Content-Type: application/x-www-form-urlencoded',
                'Content-Length: 13',
            ] + headers
            handler = self._makeOne()
            handler.handle_request(request)
            self.assertEqual(request._error, 403)
            self.assertTrue(request.channel.producer is None)
            self.assertFalse(hasattr(request, 'collector'))

    def test_handle_request_post_same_origin_allowed(self):
        request = DummyRequest('/index.html', [], '', '',
                               {'PATH_INFO': '/index.html'})
        request.command = 'POST'
        request.header = [
            'Content-Type: application/x-www-form-urlencoded',
            'Content-Length: 13',
            'Origin: http://localhost:9001',
            'Host: localhost:9001',
        ]
        handler = self._makeOne()
        handler.handle_request(request)
        self.assertIsNone(request._error)
        self.assertTrue(hasattr(request, 'collector'))

    def test_handle_request_no_view_method(self):
        request = DummyRequest('/foo.css', [], '', '', {'PATH_INFO':'/foo.css'})
        handler = self._makeOne()
        data = handler.handle_request(request)
        self.assertEqual(data, None)

    def test_handle_request_default(self):
        request = DummyRequest('/index.html', [], '', '',
                               {'PATH_INFO':'/index.html'})
        handler = self._makeOne()
        data = handler.handle_request(request)
        self.assertEqual(data, None)
        self.assertEqual(request.channel.producer.request, request)
        from supervisor.web import StatusView
        self.assertEqual(request.channel.producer.callback.__class__,StatusView)

    def test_handle_request_index_html(self):
        request = DummyRequest('/index.html', [], '', '',
                               {'PATH_INFO':'/index.html'})
        handler = self._makeOne()
        handler.handle_request(request)
        from supervisor.web import StatusView
        view = request.channel.producer.callback
        self.assertEqual(view.__class__, StatusView)
        self.assertEqual(view.context.template, 'ui/status.html')

    def test_handle_request_tail_html(self):
        request = DummyRequest('/tail.html', [], '', '',
                               {'PATH_INFO':'/tail.html'})
        handler = self._makeOne()
        handler.handle_request(request)
        from supervisor.web import TailView
        view = request.channel.producer.callback
        self.assertEqual(view.__class__, TailView)
        self.assertEqual(view.context.template, 'ui/tail.html')

    def test_handle_request_ok_html(self):
        request = DummyRequest('/tail.html', [], '', '',
                               {'PATH_INFO':'/ok.html'})
        handler = self._makeOne()
        handler.handle_request(request)
        from supervisor.web import OKView
        view = request.channel.producer.callback
        self.assertEqual(view.__class__, OKView)
        self.assertEqual(view.context.template, None)


class StatusViewTests(unittest.TestCase):
    def _getTargetClass(self):
        from supervisor.web import StatusView
        return StatusView

    def _makeOne(self, context):
        klass = self._getTargetClass()
        return klass(context)

    def test_make_callback_noaction(self):
        context = DummyContext()
        context.supervisord = DummySupervisor()
        context.template = 'ui/status.html'
        context.form = {}
        view = self._makeOne(context)
        self.assertRaises(ValueError, view.make_callback, 'process', None)

    def test_actions_for_process_use_post_actions(self):
        from supervisor.process import ProcessStates

        class Config:
            name = 'proc'

        class GroupConfig:
            name = 'group'

        class Group:
            config = GroupConfig()

        class Process:
            config = Config()
            group = Group()

            def get_state(self):
                return ProcessStates.RUNNING

        context = DummyContext()
        context.template = 'ui/status.html'
        view = self._makeOne(context)
        actions = view.actions_for_process(Process())
        by_name = dict((a['name'], a) for a in actions if a is not None)
        for name, action in (('Restart', 'restart'), ('Stop', 'stop'),
                             ('Clear Log', 'clearlog')):
            self.assertEqual(by_name[name]['action'], action)
            self.assertNotIn('href', by_name[name])
        self.assertEqual(by_name['Tail -f Stdout']['href'],
                         'logtail/group%3Aproc')
        self.assertEqual(by_name['Tail -f Stderr']['href'],
                         'logtail/group%3Aproc/stderr')

    def test_render_actions_are_post_forms(self):
        from supervisor.tests.base import DummyOptions
        from supervisor.tests.base import DummyPConfig
        from supervisor.tests.base import PopulatedDummySupervisor
        from supervisor.tests.base import DummyRequest

        options = DummyOptions()
        pconfig = DummyPConfig(options, 'proc', '/bin/proc')
        supervisor = PopulatedDummySupervisor(options, 'group', pconfig)
        group = supervisor.process_groups['group']
        group.processes['proc'].group = group
        context = DummyContext()
        context.supervisord = supervisor
        context.template = 'ui/status.html'
        context.request = DummyRequest(
            '/index.html', [], '', '', {'PATH_INFO': '/index.html'})
        context.form = {}
        context.response = {}
        view = self._makeOne(context)
        data = view.render()
        self.assertTrue(data.startswith('<!DOCTYPE html PUBLIC'), data)
        self.assertIn('action="index.html"', data)
        self.assertIn('method="post"', data)
        self.assertIn('name="action"', data)
        self.assertIn('value="restart"', data)
        self.assertIn('name="processname"', data)
        self.assertIn('value="group:proc"', data)
        self.assertIn('logtail/group%3Aproc', data)

    def test_render_noaction(self):
        context = DummyContext()
        context.supervisord = DummySupervisor()
        context.template = 'ui/status.html'
        context.request = DummyRequest('/foo', [], '', '')
        context.form = {}
        context.response = {}
        view = self._makeOne(context)
        data = view.render()
        self.assertTrue(data.startswith('<!DOCTYPE html PUBLIC'), data)

    def test_render_refresh(self):
        context = DummyContext()
        context.supervisord = DummySupervisor()
        context.template = 'ui/status.html'
        context.response = {}
        context.form = {'action':'refresh'}
        view = self._makeOne(context)
        data = view.render()
        from supervisor.http import NOT_DONE_YET
        self.assertTrue(data is NOT_DONE_YET, data)

class DummyContext:
    pass

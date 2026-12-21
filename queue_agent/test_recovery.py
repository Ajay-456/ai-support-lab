"""Exercise recovery over a real SQLite file, including reopening the queue."""
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest
from unittest.mock import Mock, patch

from .__main__ import main
from .agent import TicketAgent
from .queue import connect, decide, enqueue, process, report, show


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "queue.sqlite3"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        enqueue(self.db, {"done": "charged twice"})
        process(self.db, TicketAgent())
        decide(self.db, "done", True)
        enqueue(self.db, {"B": "private ticket", "C": "track my package", "D": "reset password"})
        self.seen = []

    def agent(self, text):
        self.seen.append(text)
        if text == "private ticket":
            raise ValueError("sensitive details")
        return TicketAgent().run(text)

    def test_reopen_then_retry_failed_tickets(self):
        failures = []
        with patch("queue_agent.agent.TicketAgent.run", side_effect=ValueError("bad")):
            count = process(self.db, TicketAgent(), on_error=failures.append)
        self.assertEqual(count, 0)
        self.assertEqual(failures, ["B", "C", "D"])
        with closing(connect(self.path)) as fresh:
            self.assertEqual(process(fresh, TicketAgent()), 3)
            self.assertEqual(process(fresh, TicketAgent()), 0)
            self.assertEqual([r["id"] for r in report(fresh, True)], ["done"])

    def test_fail_fast_by_default(self):
        with self.assertRaises(ValueError):
            process(self.db, Mock(run=self.agent))
        self.assertEqual(self.seen, ["private ticket"])
        self.assertEqual(len(list(report(self.db, status="queued"))), 3)

    def test_cli_reports_partial_failure_and_recovers(self):
        out, err = StringIO(), StringIO()
        original = TicketAgent.run

        def failing(agent, text):
            self.seen.append(text)
            if text == "private ticket":
                raise RuntimeError("sensitive details")
            return original(agent, text)

        with patch("sys.argv", ["queue_agent", "--db", str(self.path), "resume", "--continue-on-error"]), \
                patch.object(TicketAgent, "run", failing), redirect_stdout(out), redirect_stderr(err), \
                self.assertRaises(SystemExit) as stopped:
            main()
        self.assertEqual(stopped.exception.code, 1)
        self.assertEqual(self.seen, ["private ticket", "track my package", "reset password"])
        self.assertIn("Processed 2 tickets", out.getvalue())
        self.assertIn('"B"', err.getvalue())
        self.assertNotIn("sensitive details", err.getvalue())
        self.assertNotIn("private ticket", err.getvalue())
        self.assertEqual(show(self.db, "B")["status"], "queued")
        self.assertEqual(show(self.db, "C")["status"], "pending")
        self.assertEqual(show(self.db, "D")["status"], "pending")
        self.assertEqual(process(self.db, TicketAgent()), 1)
        self.assertEqual(show(self.db, "done")["status"], "approved")

    def test_interrupt_propagates(self):
        with patch.object(TicketAgent, "run", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            process(self.db, TicketAgent(), on_error=self.fail)
        self.assertEqual(show(self.db, "B")["status"], "queued")

    def test_empty_pass_after_success(self):
        self.assertEqual(process(self.db, TicketAgent(), on_error=self.fail), 3)
        self.assertEqual(process(self.db, TicketAgent(), on_error=self.fail), 0)

    def test_database_errors_are_not_skipped(self):
        agent = Mock()
        agent.run.side_effect = sqlite3.OperationalError("storage unavailable")
        with self.assertRaises(sqlite3.OperationalError):
            process(self.db, agent, on_error=self.fail)
        self.assertEqual(agent.run.call_count, 1)
        self.assertEqual(len(list(report(self.db, status="queued"))), 3)

    def test_new_work_waits_for_the_next_pass(self):
        def append_ticket(key):
            if key == "B":
                with closing(connect(self.path)) as writer:
                    enqueue(writer, {"E": "track my package"})

        agent = Mock()
        agent.run.side_effect = ValueError("bad")
        self.assertEqual(process(self.db, agent, on_error=append_ticket), 0)
        self.assertEqual(agent.run.call_count, 3)
        self.assertEqual(show(self.db, "E")["status"], "queued")

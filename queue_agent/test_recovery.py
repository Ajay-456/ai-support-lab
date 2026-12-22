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

    def invoke(self, *args):
        out, err = StringIO(), StringIO()
        with patch("sys.argv", ["queue_agent", "--db", str(self.path), *args]), \
                redirect_stdout(out), redirect_stderr(err):
            try:
                main()
            except SystemExit as stopped:
                return stopped.code, out.getvalue(), err.getvalue()
        return 0, out.getvalue(), err.getvalue()

    def test_fail_fast_identifies_ticket_without_echoing_agent_errors(self):
        batch = self.path.with_suffix(".csv")
        batch.write_text("id,text\nE,charged twice\n", encoding="utf-8")
        for args, error in [(("run", str(batch)), RuntimeError), (("resume",), ValueError)]:
            with self.subTest(args=args), patch.object(
                TicketAgent, "run", side_effect=error("private ticket")
            ) as run:
                code, out, err = self.invoke(*args)
                self.assertEqual(code, 1)
                run.assert_called_once_with("private ticket")
                self.assertIn('"B"', err)
                self.assertIn("queued", err)
                self.assertNotIn("private ticket", err + out)
                self.assertNotIn("Traceback", err)
                self.assertEqual([r["id"] for r in report(self.db, status="queued")],
                                 ["B", "C", "D", "E"])

    def test_targeted_resume_skips_blocker_and_leaves_other_work_alone(self):
        self.assertEqual(self.invoke("resume", "--ticket", "C"), (0, "Processed 1 tickets\n", ""))
        self.assertEqual(show(self.db, "C")["status"], "pending")
        self.assertEqual([r["id"] for r in report(self.db, status="queued")], ["B", "D"])
        self.assertEqual([r["id"] for r in report(self.db, True)], ["done"])

    def test_targeted_resume_rejects_missing_and_completed_ids(self):
        self.invoke("resume", "--ticket", "C")
        self.invoke("resume", "--ticket", "B")
        self.assertEqual(show(self.db, "B")["status"], "review")
        with patch.object(TicketAgent, "run") as run:
            for key in ["unknown", "done", "C", "B", ""]:
                with self.subTest(key=key):
                    code, out, err = self.invoke("resume", "--ticket", key)
                    self.assertEqual(code, 2)
                    self.assertIn("queued", err)
                    self.assertEqual(out, "")
            run.assert_not_called()

    def test_targeted_failure_escapes_id_and_allows_retry(self):
        key = "O'Neil\nX"
        enqueue(self.db, {key: "reset password"})
        with patch.object(TicketAgent, "run", side_effect=RuntimeError("secret")):
            code, out, err = self.invoke("resume", "--ticket", key)
        self.assertEqual(code, 1)
        self.assertIn('"O\'Neil\\nX"', err)
        self.assertNotIn("secret", out + err)
        self.assertEqual(show(self.db, key)["status"], "queued")
        self.assertEqual(self.invoke("resume", "--ticket", key)[0], 0)
        self.assertEqual(show(self.db, key)["status"], "pending")

    def test_target_and_continue_are_mutually_exclusive(self):
        self.assertEqual(self.invoke("resume", "--ticket", "C", "--continue-on-error")[0], 2)
        self.assertEqual(show(self.db, "C")["status"], "queued")

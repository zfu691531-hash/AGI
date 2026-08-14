from AGI.services.task_automation import TaskAutomationWorker


def test_task_automation_worker_runs_the_durable_due_task_claim():
    class FakeService:
        def __init__(self):
            self.calls = 0

        def trigger_due_tasks(self):
            self.calls += 1
            return ["task-1"]

    service = FakeService()
    worker = TaskAutomationWorker(service=service)

    assert worker.run_pending_once() == ["task-1"]
    assert service.calls == 1

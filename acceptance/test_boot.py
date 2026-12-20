# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase


class Bootstrap(TestCase):
    def test_database_and_local_surface(self):
        self.assertEqual(connection.vendor, "postgresql")
        loader = MigrationExecutor(connection)
        self.assertFalse(loader.migration_plan(loader.loader.graph.leaf_nodes()))
        self.assertContains(self.client.get("/"), "港序")
        self.assertEqual(self.client.get("/ready/").json(), {"stage": "R0", "channel": "offline"})

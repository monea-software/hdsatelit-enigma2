# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Plugins send source-destination pairs; jobs run via Task, without copying on the interface thread.

__all__ = ("copyFiles", "moveFiles")


def _transfer(files, name, move):
	from os import fspath
	from Components.Task import Job, Task, ReturncodePostcondition, job_manager

	# We keep the pairs even if the caller changes their list after return.
	pairs = tuple((fspath(source), fspath(destination)) for source, destination in files)
	job = Job(name)
	command = "/bin/mv" if move else "/bin/cp"
	for source, destination in pairs:
		task = Task(job, name)
		args = [command]
		if not move:
			args.append("-p")
		args.extend(("--", source, destination))
		task.setCommandline(command, args)
		task.postconditions.append(ReturncodePostcondition())
	job_manager.AddJob(job)
	return job


def copyFiles(files, name):
	"""Schedules copying of pairs (source, destination); returns the Task job."""
	return _transfer(files, name, False)


def moveFiles(files, name):
	"""Schedules moving of pairs (source, destination); returns the Task job."""
	return _transfer(files, name, True)

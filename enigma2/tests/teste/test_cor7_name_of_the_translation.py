# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""31.12.2026: a loop "for _ in range(20)" in the start of the interface made "_" a local name, and "_" is the translation there: every start ended in UnboundLocalError. The unit tests could not
see it; the start of a real image on the PC did. No function of mytest.py may give "_" a value and also use it."""
import ast
import os
import unittest

MYTEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "mytest.py")
INNER = (ast.FunctionDef, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def own_names(node, out):
	for child in ast.iter_child_nodes(node):
		if not isinstance(child, INNER):
			if isinstance(child, ast.Name) and child.id == "_":
				out.append(child)
			own_names(child, out)
	return out


class NameOfTheTranslation(unittest.TestCase):
	def test_mytest(self):
		with open(MYTEST, encoding="utf-8") as f:
			tree = ast.parse(f.read())
		for f in ast.walk(tree):
			if isinstance(f, ast.FunctionDef):
				names = own_names(f, [])
				stored = [n.lineno for n in names if isinstance(n.ctx, ast.Store)]
				used = [n.lineno for n in names if isinstance(n.ctx, ast.Load)]
				self.assertFalse(stored and used, "%s: '_' gets a value on %s and is the translation on %s" % (f.name, stored, used))


if __name__ == "__main__":
	unittest.main()

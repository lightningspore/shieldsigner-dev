# SPDX-License-Identifier: MIT
"""Backport 3rdIteration/seedsigner f5de0d3c as merged in d863d16 (MIT)."""
import ast


def clear_pending_message(start):
    """Apply once to the B13 Controller.start AST in both firmware paths."""
    homes = [n for n in ast.walk(start) if isinstance(n, ast.If)
             and ast.unparse(n.test) == 'next_destination.View_cls == MainMenuView']
    if len(homes) != 1:
        raise ValueError('Review upstream Home dispatch before applying the B13 backport')
    body = homes[0].body
    markers = [i for i, stmt in enumerate(body)
               if ast.unparse(stmt) == 'self.sign_message_with_satochip = False']
    if len(markers) != 1 or any(isinstance(n, ast.Attribute) and n.attr == 'sign_message_data'
                                for stmt in body for n in ast.walk(stmt)):
        raise ValueError('Review upstream message cleanup and retire the B13 backport')
    body.insert(markers[0] + 1, ast.parse('self.sign_message_data = None').body[0])

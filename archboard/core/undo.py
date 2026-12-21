"""QUndoCommand implementations for all reversible ArchBoard scene edits."""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from PySide6.QtGui import QUndoCommand

from archboard.core.models import BoardItem

if TYPE_CHECKING:
    from archboard.canvas.scene import BoardScene


class AddItemsCommand(QUndoCommand):
    def __init__(self, scene: "BoardScene", items: list[BoardItem], text: str = "Add Items") -> None:
        super().__init__(text)
        self.scene = scene
        self.items = [copy.deepcopy(it) for it in items]

    def redo(self) -> None:
        self.scene.begin_batch_mutation()
        try:
            for it in self.items:
                restored = copy.deepcopy(it)
                restored.deleted = False
                restored.touch()
                self.scene.apply_item_upsert(restored)
        finally:
            self.scene.end_batch_mutation()
        self.scene.notify_document_mutated()

    def undo(self) -> None:
        self.scene.begin_batch_mutation()
        try:
            for it in self.items:
                self.scene.apply_item_delete(it.id)
        finally:
            self.scene.end_batch_mutation()
        self.scene.notify_document_mutated()


class DeleteItemsCommand(QUndoCommand):
    def __init__(self, scene: "BoardScene", item_ids: list[str], text: str = "Delete Items") -> None:
        super().__init__(text)
        self.scene = scene
        self.snapshots: list[BoardItem] = []
        for iid in item_ids:
            model = self.scene.document.get_item(iid)
            if model is not None and not model.deleted:
                self.snapshots.append(copy.deepcopy(model))

    def redo(self) -> None:
        self.scene.begin_batch_mutation()
        try:
            for snap in self.snapshots:
                self.scene.apply_item_delete(snap.id)
        finally:
            self.scene.end_batch_mutation()
        self.scene.notify_document_mutated()

    def undo(self) -> None:
        self.scene.begin_batch_mutation()
        try:
            for snap in self.snapshots:
                restored = copy.deepcopy(snap)
                restored.deleted = False
                restored.touch()
                self.scene.apply_item_upsert(restored)
        finally:
            self.scene.end_batch_mutation()
        self.scene.notify_document_mutated()


class ModifyItemsCommand(QUndoCommand):
    def __init__(
        self,
        scene: "BoardScene",
        before_items: list[BoardItem],
        after_items: list[BoardItem],
        text: str = "Modify Items",
    ) -> None:
        super().__init__(text)
        self.scene = scene
        self.before_items = [copy.deepcopy(it) for it in before_items]
        self.after_items = [copy.deepcopy(it) for it in after_items]

    def redo(self) -> None:
        self.scene.begin_batch_mutation()
        try:
            for it in self.after_items:
                cloned = copy.deepcopy(it)
                cloned.touch()
                self.scene.apply_item_upsert(cloned)
        finally:
            self.scene.end_batch_mutation()
        self.scene.notify_document_mutated()

    def undo(self) -> None:
        self.scene.begin_batch_mutation()
        try:
            for it in self.before_items:
                cloned = copy.deepcopy(it)
                cloned.touch()
                self.scene.apply_item_upsert(cloned)
        finally:
            self.scene.end_batch_mutation()
        self.scene.notify_document_mutated()


class ReplaceItemsCommand(QUndoCommand):
    """Used by Partial Eraser: replaces original strokes with split sub-strokes in one undo step."""

    def __init__(
        self,
        scene: "BoardScene",
        removed_ids: list[str],
        added_items: list[BoardItem],
        text: str = "Partial Erase",
    ) -> None:
        super().__init__(text)
        self.scene = scene
        self.removed_snapshots: list[BoardItem] = []
        for iid in removed_ids:
            model = self.scene.document.get_item(iid)
            if model is not None and not model.deleted:
                self.removed_snapshots.append(copy.deepcopy(model))
        self.added_items = [copy.deepcopy(it) for it in added_items]

    def redo(self) -> None:
        self.scene.begin_batch_mutation()
        try:
            for snap in self.removed_snapshots:
                self.scene.apply_item_delete(snap.id)
            for it in self.added_items:
                cloned = copy.deepcopy(it)
                cloned.deleted = False
                cloned.touch()
                self.scene.apply_item_upsert(cloned)
        finally:
            self.scene.end_batch_mutation()
        self.scene.notify_document_mutated()

    def undo(self) -> None:
        self.scene.begin_batch_mutation()
        try:
            for it in self.added_items:
                self.scene.apply_item_delete(it.id)
            for snap in self.removed_snapshots:
                restored = copy.deepcopy(snap)
                restored.deleted = False
                restored.touch()
                self.scene.apply_item_upsert(restored)
        finally:
            self.scene.end_batch_mutation()
        self.scene.notify_document_mutated()

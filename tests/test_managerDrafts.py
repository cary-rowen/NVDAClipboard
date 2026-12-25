# A part of the NVDA Clipboard add-on for NVDA.
# Copyright (C) 2026 Cary-rowen <cary-rowen@outlook.com>
# This file is covered by the GNU General Public License.
# See the file COPYING.txt for more details.

"""Tests for clipboard manager draft creation without loading NVDA."""

from __future__ import annotations

from types import MethodType, SimpleNamespace
import unittest
from unittest.mock import Mock

from tests._manager_loader import loadManagerModule


ClipboardManagerFrame = loadManagerModule("nvdaClipboardManagerDraftTests").ClipboardManagerFrame
_refreshFromController = ClipboardManagerFrame.refreshFromController
_restoreEditorOffsetFromClipboardNavigation = (
	ClipboardManagerFrame._restoreEditorOffsetFromClipboardNavigation
)
_startPlainTextDraft = ClipboardManagerFrame._startPlainTextDraft
_markSystemClipboardTextSaved = ClipboardManagerFrame._markSystemClipboardTextSaved
_onNewEntry = ClipboardManagerFrame._onNewEntry


class ManagerDraftTests(unittest.TestCase):
	"""Verify creation of blank manager text drafts."""

	def testNewEntryStartsBlankDraftInSelectedCategory(self) -> None:
		"""Replace saved content with a focused blank draft after confirmation."""
		editor = Mock()
		manager = SimpleNamespace(
			_baselineText="old",
			_isSearchSessionActive=False,
			_confirmDirtyChanges=Mock(return_value=True),
			_dirtyStateNeedsCheck=True,
			_getSelectedCategory=Mock(return_value="Saved"),
			_isDirty=True,
			_setContent=Mock(),
			_updateUiState=Mock(),
			editor=editor,
		)
		manager._startPlainTextDraft = MethodType(_startPlainTextDraft, manager)

		_onNewEntry(manager, object())

		manager._setContent.assert_called_once_with(
			"",
			isEditable=True,
			category="Saved",
			itemKey=None,
			kind="plainText",
			hasImage=False,
			canUpload=True,
			isDraft=True,
		)
		self.assertEqual("", manager._baselineText)
		self.assertFalse(manager._isDirty)
		self.assertFalse(manager._dirtyStateNeedsCheck)
		editor.SetFocus.assert_called_once_with()

	def testNewEntryKeepsContentWhenDirtyConfirmationIsCancelled(self) -> None:
		"""Leave the existing content untouched when the user cancels."""
		manager = SimpleNamespace(
			_confirmDirtyChanges=Mock(return_value=False),
			_isSearchSessionActive=False,
			_startPlainTextDraft=Mock(),
			editor=Mock(),
		)

		_onNewEntry(manager, object())

		manager._startPlainTextDraft.assert_not_called()
		manager.editor.SetFocus.assert_not_called()

	def testRefreshKeepsCleanDraftAfterSavedContentChanges(self) -> None:
		"""Keep a newly started draft when the preceding save queues a refresh."""
		manager = SimpleNamespace(
			_contentActiveKey=1,
			_contentEditable=True,
			_contentItemKey=None,
			_isSearchSessionActive=False,
			_selectedCategory="Saved",
			_getActiveItemKey=Mock(return_value=2),
			_getSelectedCategory=Mock(return_value="Saved"),
			_hasDirtyChanges=Mock(return_value=False),
			_loadActiveItem=Mock(),
			_refreshCategories=Mock(),
			_reloadItemsFromController=Mock(),
			_searchFilter=SimpleNamespace(getListState=Mock(return_value=(1, 0, (1,))), reset=Mock()),
			_showError=Mock(),
			_syncEnteredSearchResult=Mock(),
			_updateUiState=Mock(),
		)

		_refreshFromController(manager)

		self.assertEqual(2, manager._contentActiveKey)
		manager._loadActiveItem.assert_not_called()
		manager._updateUiState.assert_called_once_with()

	def testSystemClipboardSaveSurvivesHistoryRefresh(self) -> None:
		"""Keep saved clipboard text visible when its history write refreshes the list."""
		editor = Mock()
		editor.GetValue.return_value = "first\nsecond"
		manager = SimpleNamespace(
			_baselineText="first",
			_contentActiveKey=1,
			_contentEditable=True,
			_contentItemKey=1,
			_contentSourceText="first",
			_dirtyStateNeedsCheck=False,
			_isDirty=False,
			_isSearchSessionActive=False,
			_selectedCategory="history",
			_getActiveItemKey=Mock(return_value=2),
			_getSelectedCategory=Mock(return_value="history"),
			_hasDirtyChanges=Mock(return_value=False),
			_loadActiveItem=Mock(),
			_refreshCategories=Mock(),
			_reloadItemsFromController=Mock(),
			_searchFilter=SimpleNamespace(getListState=Mock(return_value=(1, 0, (1,))), reset=Mock()),
			_showError=Mock(),
			_syncEnteredSearchResult=Mock(),
			_updateUiState=Mock(),
			editor=editor,
		)

		_markSystemClipboardTextSaved(manager, "first\nsecond")
		_refreshFromController(manager)

		self.assertIsNone(manager._contentItemKey)
		self.assertEqual("first\nsecond", manager._contentSourceText)
		self.assertEqual(2, manager._contentActiveKey)
		manager._loadActiveItem.assert_not_called()

	def testSystemClipboardSaveBindsReturnedHistoryItem(self) -> None:
		"""Bind a clean saved clipboard draft to the history item returned by storage."""
		editor = Mock()
		editor.GetValue.return_value = "saved"
		reloadItems = Mock()
		manager = SimpleNamespace(
			_baselineText="saved",
			_contentActiveKey=1,
			_contentEditable=True,
			_contentItemKey=None,
			_contentSourceText="saved",
			_dirtyStateNeedsCheck=False,
			_isDirty=False,
			_isSearchSessionActive=False,
			_itemKeys=(42,),
			_selectedCategory="history",
			_getActiveItemKey=Mock(return_value=1),
			_getSelectedCategory=Mock(return_value="history"),
			_hasDirtyChanges=Mock(return_value=False),
			_loadActiveItem=Mock(),
			_refreshCategories=Mock(),
			_reloadItemsFromController=reloadItems,
			_searchFilter=SimpleNamespace(getListState=Mock(return_value=(1, 0, (1,))), reset=Mock()),
			_showError=Mock(),
			_syncEnteredSearchResult=Mock(),
			_updateUiState=Mock(),
			controller=SimpleNamespace(isHistoryCategory=Mock(return_value=True)),
			editor=editor,
		)

		def loadActiveItem(*, confirmDirty: bool, preserveEditorPosition: bool) -> None:
			self.assertTrue(preserveEditorPosition)
			self.assertFalse(confirmDirty)
			manager._contentItemKey = 42
			manager._contentActiveKey = 42

		manager._loadActiveItem.side_effect = loadActiveItem

		_refreshFromController(manager, preferredHistoryItemId=42, expectedText="saved")

		self.assertEqual(2, reloadItems.call_count)
		self.assertEqual(
			{"preferredKey": 42},
			reloadItems.call_args.kwargs,
		)
		manager._loadActiveItem.assert_called_once_with(confirmDirty=False, preserveEditorPosition=True)
		self.assertEqual(42, manager._contentItemKey)
		self.assertEqual(42, manager._contentActiveKey)

	def testRefreshPreservesEditorInsertionPointForCurrentStoredContent(self) -> None:
		"""Keep the editor cursor where it was when a copy triggers a refresh."""
		manager = SimpleNamespace(
			_contentActiveKey=1,
			_contentEditable=True,
			_contentItemKey=7,
			_contentSourceText="example text",
			_isSearchSessionActive=False,
			_selectedCategory="Saved",
			_getEditorCodePointOffset=Mock(return_value=5),
			_getActiveItemKey=Mock(return_value=7),
			_getSelectedCategory=Mock(return_value="Saved"),
			_hasDirtyChanges=Mock(return_value=False),
			_loadActiveItem=Mock(),
			_refreshCategories=Mock(),
			_reloadItemsFromController=Mock(),
			_searchFilter=SimpleNamespace(getListState=Mock(return_value=(1, 0, (1,))), reset=Mock()),
			_setEditorCodePointOffset=Mock(),
			_showError=Mock(),
			_syncEnteredSearchResult=Mock(),
			_updateUiState=Mock(),
		)

		_refreshFromController(manager)

		manager._loadActiveItem.assert_called_once_with(confirmDirty=False, preserveEditorPosition=True)
		manager._setEditorCodePointOffset.assert_not_called()
		manager._showError.assert_not_called()

	def testOpeningCanUseCurrentClipboardNavigationOffset(self) -> None:
		"""Use clipboard navigation only to choose the initial editor cursor."""
		manager = SimpleNamespace(
			_contentSourceText="first\r\nsecond",
			_setEditorCodePointOffset=Mock(),
			controller=SimpleNamespace(getCurrentNavigationOffsetForText=Mock(return_value=8)),
		)

		_restoreEditorOffsetFromClipboardNavigation(manager)

		manager.controller.getCurrentNavigationOffsetForText.assert_called_once_with("first\r\nsecond")
		manager._setEditorCodePointOffset.assert_called_once_with(7)


class ManagerSavePositionTests(unittest.TestCase):
	def _manager(self):
		text = "first\nsecond \U0001f600 line\nlast"
		editor = Mock()
		editor.GetValue.return_value = text
		editor.GetSelection.return_value = (9, 14)
		editor.ChangeValue.side_effect = lambda value: setattr(editor.GetValue, "return_value", value)
		manager = SimpleNamespace(
			editor=editor,
			contentLabel=Mock(),
			_contentEditable=True,
			_contentCategory="Saved",
			_contentSourceText=text,
			_contentItemKey=1,
			_contentActiveKey=1,
			_activeItemIndex=0,
			_isSearchSessionActive=False,
			_getActiveItemKey=Mock(return_value=42),
			_getActiveItemIndex=Mock(return_value=0),
			_getSelectedCategory=Mock(return_value="Saved"),
			_getSelectedItemKeys=Mock(return_value=()),
			_cancelPendingItemLoad=Mock(),
			_getContentKindLabel=Mock(return_value="Plain text"),
			_updateUiState=Mock(),
			_canEditContent=Mock(return_value=True),
			_saveText=Mock(return_value=True),
			_reloadItemsFromController=Mock(),
			_showError=Mock(),
			Close=Mock(),
			controller=SimpleNamespace(
				isHistoryCategory=Mock(return_value=False),
				getItemDetails=Mock(
					return_value=SimpleNamespace(
						key=42,
						content=text,
						isEditable=True,
						kind="plainText",
						hasImage=False,
						canUpload=True,
					),
				),
			),
		)
		for name in ("_loadActiveItem", "_setContent", "_markContentSaved"):
			setattr(manager, name, MethodType(getattr(ClipboardManagerFrame, name), manager))
		return manager

	def testCategorySaveKeepsEditorAndBindsSavedEntry(self):
		manager = self._manager()
		self.assertTrue(ClipboardManagerFrame._saveVisibleContent(manager, closeAfterSave=False))
		manager._saveText.assert_called_once_with("Saved", manager.editor.GetValue(), notifyManager=False)
		manager.editor.ChangeValue.assert_not_called()
		manager.editor.SetInsertionPoint.assert_not_called()
		manager.editor.SetSelection.assert_not_called()
		self.assertEqual((9, 14), manager.editor.GetSelection())
		self.assertEqual(42, manager._contentItemKey)
		self.assertFalse(manager._isDirty)
		manager._showError.assert_not_called()

	def testHistorySaveRefreshKeepsEditor(self):
		manager = self._manager()
		manager.controller.isHistoryCategory.return_value = True
		manager._contentItemKey = None
		manager._baselineText = manager.editor.GetValue()
		manager._selectedCategory = "Saved"
		manager._itemKeys = (42,)
		manager._hasDirtyChanges = Mock(return_value=False)
		manager._refreshCategories = Mock()
		manager._searchFilter = SimpleNamespace(getListState=Mock(return_value=(1, 0, (1,))))
		_refreshFromController(manager, preferredHistoryItemId=42, expectedText=manager.editor.GetValue())
		manager.editor.ChangeValue.assert_not_called()
		manager.editor.SetInsertionPoint.assert_not_called()
		self.assertEqual(42, manager._contentItemKey)
		manager._showError.assert_not_called()

	def testUnchangedWindowsNewlinesKeepEditor(self):
		manager = self._manager()
		manager.controller.getItemDetails.return_value.content = manager.editor.GetValue().replace(
			"\n",
			"\r\n",
		)
		manager._loadActiveItem(confirmDirty=False, preserveEditorPosition=True)
		manager.editor.ChangeValue.assert_not_called()
		manager.editor.SetInsertionPoint.assert_not_called()

	def testChangedContentOrExplicitNavigationStillResetsEditor(self):
		for preserve, text, category in (
			(True, "different", "Saved"),
			(False, None, "Saved"),
			(True, None, "Other"),
		):
			with self.subTest(preserve=preserve, text=text, category=category):
				manager = self._manager()
				manager._getSelectedCategory.return_value = category
				if text is not None:
					manager.controller.getItemDetails.return_value.content = text
				manager._loadActiveItem(confirmDirty=False, preserveEditorPosition=preserve)
				manager.editor.ChangeValue.assert_called_once()
				manager.editor.SetInsertionPoint.assert_called_once_with(0)

	def testDeclinedSaveDoesNotReloadOrChangeEditor(self):
		manager = self._manager()
		manager._saveText.return_value = False
		self.assertFalse(ClipboardManagerFrame._saveVisibleContent(manager, closeAfterSave=False))
		manager._reloadItemsFromController.assert_not_called()
		manager.editor.ChangeValue.assert_not_called()
		manager.editor.SetInsertionPoint.assert_not_called()

from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tests._manager_loader import fakeNvdaModules
from tests._module_loader import createAddonPackage, loadAddonModule
from tests.test_clipboardMonitor import clipboardMonitor
from tests.test_fileSize import fileSize
from tests.test_textStats import textStats
from tests.test_workerPipelines import controllerModule, _createController, _ManualWorker


_PACKAGE = "nvdaClipboardSummaryOptionsTests"
createAddonPackage(_PACKAGE)
formatting = loadAddonModule(
	f"{_PACKAGE}.summary.formatting",
	injectedModules={
		**fakeNvdaModules(extraModuleNames=("colors",)),
		f"{_PACKAGE}.clipboard.monitor": clipboardMonitor,
	},
)
_CONFIG = SimpleNamespace(conf=SimpleNamespace(spec={}), AggregatedSection=dict)
configuration = loadAddonModule(f"{_PACKAGE}.configuration", injectedModules={"config": _CONFIG})
_TEXT_FIELDS = formatting.TEXT_STATISTIC_FIELDS | {"line", "column"}
_IMAGE_FIELDS = frozenset({"dimensions", "orientation", "pixelProperties"})


class SummaryOptionsTests(unittest.TestCase):
	def testSettingsRoundTrip(self):
		helper = Mock()
		helper.addLabeledControl.side_effect = lambda *args, **kwargs: Mock()
		modules = fakeNvdaModules(
			{
				"gui": {"guiHelper": SimpleNamespace(BoxSizerHelper=Mock(return_value=helper))},
				"wx": {"CheckBox": Mock(), "StaticText": Mock()},
			},
			extraModuleNames=("core", "queueHandler", "gui.settingsDialogs"),
		)
		modules[f"{_PACKAGE}.tiantan.sync"] = SimpleNamespace(
			getTiantanSupportState=lambda: SimpleNamespace(isAvailable=True),
		)
		settings = loadAddonModule(f"{_PACKAGE}.settingsPanel", injectedModules=modules)
		section = {
			"excludedSummaryFields": ["column", "dimensions"],
			"navigationSplitMode": "windowsWord",
			"splitCamelCase": True,
			"separatePunctuation": False,
			"showClipboardContentAsPlainText": False,
			"tiantanEnabled": False,
			"pageLineCount": 10,
			"confirmOnClose": True,
		}
		with patch.object(configuration.config, "conf", {"nvdaClipboard": section}):
			panel = settings.NVDAClipboardSettingsPanel()
			panel.makeSettings(Mock())
			fields = [field for field, _label in settings._SUMMARY_FIELDS]
			self.assertEqual(
				_TEXT_FIELDS | _IMAGE_FIELDS | formatting.FILE_STATISTIC_FIELDS | {"itemCount"},
				set(fields),
			)
			self.assertEqual(len(fields), len(set(fields)))
			self.assertEqual(
				{"column", "dimensions"},
				{
					field
					for index, field in enumerate(fields)
					if index not in panel.summaryFieldsList.CheckedItems
				},
			)
			panel.navigationSplitChoice.GetSelection.return_value = 0
			for checked in (
				list(range(len(fields))),
				[],
				[fields.index("line"), fields.index("pixelProperties")],
			):
				panel.summaryFieldsList.CheckedItems = checked
				panel.onSave()
				self.assertEqual(
					set(fields) - {fields[index] for index in checked},
					configuration.getExcludedSummaryFields(),
				)

	def testPositionOnlyAndMixedContentWithoutStatistics(self):
		controller = _createController(_ManualWorker())
		controller.navigator.getLineAndColumn.return_value = (1, 2)
		for contentType, expected in (
			(clipboardMonitor.ClipboardContentType.TEXT, "Plain text: line 1, column 2"),
			(
				clipboardMonitor.ClipboardContentType.TEXT_AND_IMAGE,
				"Text and image: landscape: line 1, column 2",
			),
		):
			with self.subTest(contentType=contentType):
				with patch.object(
					controllerModule,
					"TextStatisticsCalculation",
					textStats.TextStatisticsCalculation,
				):
					controller._applyCurrentSnapshot(
						clipboardMonitor.ClipboardSnapshot(
							contentType,
							text="hello",
							imageWidth=20,
							imageHeight=10,
							imageTransparentPercentage=100,
						),
					)
				with (
					patch.object(controller._summaryCalculation, "start") as start,
					patch.object(controllerModule, "FileSizeCalculation", fileSize.FileSizeCalculation),
					patch.object(
						controllerModule,
						"getExcludedSummaryFields",
						return_value=(formatting.TEXT_STATISTIC_FIELDS | {"dimensions", "pixelProperties"}),
					),
					patch.object(controllerModule.ui, "message") as message,
				):
					controller.reportClipboardSummary()
					start.assert_not_called()
					message.assert_called_once_with(expected)

	def testSelectedFileCountWithNoResults(self):
		for complete, expected in ((False, "Files; calculating contents"), (True, "Files")):
			with self.subTest(complete=complete):
				self.assertEqual(
					expected,
					formatting.formatFileSizeSummary(
						"Files",
						fileSize.FileSizeProgress(fileCount=1, isComplete=complete),
						frozenset({"byteCount", "fileCount"}),
					),
				)

	def setUp(self):
		self.statistics = textStats.TextStatistics(2, 12, 10, 3, 2, 1)
		self.progress = textStats.TextStatisticsProgress(self.statistics, True)

	def testEachTextFieldCanBeReportedAlone(self):
		for field, expected in {
			"line": "Plain text: line 4",
			"column": "Plain text: column 5",
			"lineCount": "Plain text, 2 lines in total",
			"characterCount": "Plain text; 12 characters (including whitespace)",
			"nonWhitespaceCharacterCount": "Plain text; 10 characters (excluding whitespace)",
			"hanCharacterCount": "Plain text; 3 Han characters",
			"punctuationCount": "Plain text; 2 punctuation marks",
			"symbolCount": "Plain text; 1 symbol",
		}.items():
			with self.subTest(field=field):
				self.assertEqual(
					expected,
					formatting.formatTextStatisticsReport(
						"Plain text",
						4,
						5,
						self.progress,
						_TEXT_FIELDS - {field},
					),
				)

	def testDefaultTextAndNoDetails(self):
		self.assertEqual(
			"Plain text: line 4, column 5, 2 lines in total; 12 characters (including whitespace), "
			"10 characters (excluding whitespace); including 3 Han characters, 2 punctuation marks, 1 symbol",
			formatting.formatTextStatisticsReport("Plain text", 4, 5, self.progress),
		)
		for progress in (self.progress, textStats.TextStatisticsProgress()):
			self.assertEqual(
				"Plain text",
				formatting.formatTextStatisticsReport(
					"Plain text",
					4,
					5,
					progress,
					_TEXT_FIELDS,
				),
			)
		zero = replace(self.statistics, hanCharacterCount=0)
		self.assertEqual(
			"Plain text",
			formatting.formatTextStatisticsReport(
				"Plain text",
				4,
				5,
				textStats.TextStatisticsProgress(zero, True),
				_TEXT_FIELDS - {"hanCharacterCount"},
			),
		)

	def testFileFieldsAndIncompleteResults(self):
		progress = fileSize.FileSizeProgress(byteCount=123, fileCount=2, directoryCount=3, isComplete=True)
		for field, detail in {
			"byteCount": formatting.formatDataSize(123),
			"fileCount": "2 files",
			"directoryCount": "3 folders",
		}.items():
			with self.subTest(field=field):
				self.assertEqual(
					"Files; contents total " + detail,
					formatting.formatFileSizeSummary(
						"Files",
						progress,
						formatting.FILE_STATISTIC_FIELDS - {field},
					),
				)
		self.assertEqual(
			"Files",
			formatting.formatFileSizeSummary(
				"Files",
				fileSize.FileSizeProgress(),
				formatting.FILE_STATISTIC_FIELDS,
			),
		)
		self.assertIn(
			"incomplete results",
			formatting.formatFileSizeSummary(
				"Files",
				progress._replace(directoryCount=0, isIncomplete=True),
				frozenset({"byteCount", "fileCount"}),
			),
		)
		self.assertIn(
			"could not calculate",
			formatting.formatFileSizeSummary(
				"Files",
				fileSize.FileSizeProgress(isComplete=True, isIncomplete=True),
				frozenset({"byteCount"}),
			),
		)

	def testImageFieldsAndFileType(self):
		snapshot = clipboardMonitor.ClipboardSnapshot(
			clipboardMonitor.ClipboardContentType.IMAGE,
			imageWidth=20,
			imageHeight=10,
			imageTransparentPercentage=100,
		)
		for field, expected in {
			"dimensions": "Image: 20 by 10 pixels",
			"orientation": "Image: landscape",
			"pixelProperties": "Image; fully transparent",
		}.items():
			with self.subTest(field=field):
				self.assertEqual(expected, formatting.formatCurrentSummary(snapshot, _IMAGE_FIELDS - {field}))
		self.assertEqual("Image", formatting.formatCurrentSummary(snapshot, _IMAGE_FIELDS))
		for effect, expected in ((1, "Copied files"), (2, "Cut files"), (4, "Linked files")):
			files = clipboardMonitor.ClipboardSnapshot(
				clipboardMonitor.ClipboardContentType.FILES,
				files=("a",),
				preferredDropEffect=effect,
			)
			self.assertEqual(expected, formatting.formatCurrentSummary(files, frozenset({"itemCount"})))

	def testConfigurationUsesCurrentProfileAndStableNames(self):
		self.assertEqual(
			"string_list(default=list())",
			_CONFIG.conf.spec["nvdaClipboard"]["excludedSummaryFields"],
		)
		section = {"excludedSummaryFields": ["column", "unknownFutureField"]}
		with patch.object(configuration, "getSection", return_value=section):
			self.assertEqual(
				frozenset(section["excludedSummaryFields"]),
				configuration.getExcludedSummaryFields(),
			)
			section["excludedSummaryFields"] = []
			self.assertEqual(frozenset(), configuration.getExcludedSummaryFields())

	def testControllerAppliesSettingsWithoutCopyingAgain(self):
		controller = _createController(_ManualWorker())
		controller._applyCurrentSnapshot(
			clipboardMonitor.ClipboardSnapshot(
				clipboardMonitor.ClipboardContentType.IMAGE,
				imageData=b"payload",
				imageWidth=20,
				imageHeight=10,
			),
		)
		self.assertIsNone(controller._summarySnapshot.imageData)
		with patch.object(
			controllerModule,
			"getExcludedSummaryFields",
			return_value=_IMAGE_FIELDS,
		) as options:
			with patch.object(controllerModule.ui, "message") as message:
				controller.reportClipboardSummary()
				message.assert_called_with("Image")
				options.return_value = frozenset()
				controller.reportClipboardSummary()
				message.assert_called_with("Image: 20 by 10 pixels, landscape")

	def testUnrequestedStatisticsDoNotStartAndCanBeEnabledLater(self):
		for calculationType, excluded in (
			(fileSize.FileSizeCalculation, formatting.FILE_STATISTIC_FIELDS),
			(textStats.TextStatisticsCalculation, _TEXT_FIELDS),
		):
			with self.subTest(calculation=calculationType):
				controller = _createController(_ManualWorker())
				calculation = Mock(spec=calculationType)
				controller._summaryCalculation = calculation
				controller._pendingSummaryReport = calculation
				controller._reportCalculatedSummary = Mock()
				with patch.object(controllerModule, "FileSizeCalculation", fileSize.FileSizeCalculation):
					with patch.object(
						controllerModule,
						"getExcludedSummaryFields",
						return_value=excluded,
					) as options:
						controller.reportClipboardSummary()
						calculation.start.assert_not_called()
						self.assertIsNone(controller._pendingSummaryReport)
						controller._reportCalculatedSummary.assert_called_once_with(calculation)
						options.return_value = frozenset()
						calculation.start.return_value = False
						controller.reportClipboardSummary()
						calculation.start.assert_called_once()

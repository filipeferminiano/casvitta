export { cn } from './lib/cn.ts';
export {
  formatBRL,
  formatCentsInput,
  formatDate,
  formatPhoneBR,
  formatTime,
} from './lib/format.ts';

export { Badge, badgeVariants, type BadgeProps, type BadgeVariant } from './components/Badge.tsx';
export { Button, buttonVariants, type ButtonProps } from './components/Button.tsx';
export { Checkbox, type CheckboxProps } from './components/Checkbox.tsx';
export { Chip, filterChipClass, type ChipProps } from './components/Chip.tsx';
export {
  CurrencyInput,
  parseCentsInput,
  type CurrencyInputProps,
} from './components/CurrencyInput.tsx';
export { DataTable, type DataTableColumn, type DataTableProps } from './components/DataTable.tsx';
export { Field, type FieldProps } from './components/Field.tsx';
export { IconButton, type IconButtonProps } from './components/IconButton.tsx';
export { Input, type InputProps } from './components/Input.tsx';
export { Logo, LogoMark, type LogoProps } from './components/Logo.tsx';
export { SegmentedControl, type SegmentedControlProps } from './components/SegmentedControl.tsx';
export { Select, type SelectOption, type SelectProps } from './components/Select.tsx';
export { Skeleton } from './components/Skeleton.tsx';
export { Spinner } from './components/Spinner.tsx';
export { StatTile, type StatTileProps } from './components/StatTile.tsx';
export {
  EmptyState,
  ErrorState,
  LoadingState,
  type EmptyStateProps,
  type ErrorStateProps,
  type LoadingStateProps,
} from './components/States.tsx';
export { StatusPill, type StatusPillProps } from './components/StatusPill.tsx';
export { Switch, type SwitchProps } from './components/Switch.tsx';
export { NavigationMenu } from './components/NavigationMenu.tsx';
export { Tabs, TabsContent, TabsList, TabsTrigger } from './components/Tabs.tsx';
export { FunnelBars, type FunnelBarsProps, type FunnelItem } from './components/FunnelBars.tsx';
export { Panel, PanelList, type PanelProps } from './components/Panel.tsx';
export { ToastProvider, useToast } from './components/Toast.tsx';
export { Avatar, type AvatarProps } from './components/Avatar.tsx';
export {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from './components/DropdownMenu.tsx';
export {
  FinancingSimulation,
  type FinancingSimulationProps,
} from './components/FinancingSimulation.tsx';
export {
  KanbanBoard,
  type KanbanBoardProps,
  type KanbanColumn,
} from './components/KanbanBoard.tsx';
export { cardLinkClass, LeadCard, type LeadCardProps } from './components/LeadCard.tsx';
export {
  KeyValueList,
  QualificationPanel,
  type KeyValueRow,
  type QualificationPanelProps,
} from './components/QualificationPanel.tsx';
export { StageProgress, type StageProgressProps } from './components/StageProgress.tsx';
export { Timeline, type TimelineItem } from './components/Timeline.tsx';
export {
  AiDraftComposer,
  ChatThread,
  type AiDraftComposerProps,
  type ChatItem,
  type ChatThreadProps,
} from './components/ChatThread.tsx';
export {
  CalendarWeek,
  calendarStateClasses,
  type CalendarItem,
  type CalendarItemState,
  type CalendarWeekProps,
} from './components/CalendarWeek.tsx';
export { ModuleCard, type ModuleCardProps } from './components/ModuleCard.tsx';
export {
  BudgetPicker,
  ChannelToggle,
  type BudgetPickerProps,
  type ChannelToggleProps,
} from './components/BudgetPicker.tsx';
export { BrowserFrame, PhoneFrame } from './components/Frames.tsx';
export { PhotoPlaceholder } from './components/PhotoPlaceholder.tsx';
export { PropertyCard, type PropertyCardProps } from './components/PropertyCard.tsx';
export { PropertyRow, type PropertyRowProps } from './components/PropertyRow.tsx';
export { Stepper, type StepperProps } from './components/Stepper.tsx';
export { AudienceCard, type AudienceCardProps } from './components/AudienceCard.tsx';
export { Callout, type CalloutProps } from './components/Callout.tsx';
export { ChoiceChips, type ChoiceChipsProps } from './components/ChoiceChips.tsx';
export { EstimateBox, type EstimateBoxProps } from './components/EstimateBox.tsx';
export { MapPins, type MapPin, type MapPinsProps } from './components/MapPins.tsx';
export { NumberedSteps, type NumberedStepsProps } from './components/NumberedSteps.tsx';
export { PlanCard, type PlanCardProps } from './components/PlanCard.tsx';
export { AudienceTag, AudienceTagLegend, type AudienceTagKind } from './components/AudienceTag.tsx';
export { CheckList, FeatureCard, OfferCard, type OfferCardProps } from './components/OfferCard.tsx';
export {
  PlanComparisonTable,
  type ComparisonPlan,
  type ComparisonRow,
  type ComparisonValue,
  type PlanComparisonTableProps,
} from './components/PlanComparisonTable.tsx';
export { FaqList, type FaqItem } from './components/FaqList.tsx';
export {
  AudienceSwitch,
  type AudienceSwitchItem,
  type AudienceSwitchProps,
} from './components/AudienceSwitch.tsx';
export {
  AppPreviewFrame,
  UsageMeter,
  type AppPreviewFrameProps,
  type AppPreviewNavItem,
} from './components/AppPreviewFrame.tsx';
export {
  Breadcrumbs,
  type BreadcrumbItem,
  type BreadcrumbsProps,
} from './components/Breadcrumbs.tsx';
export {
  Tooltip,
  TooltipProvider,
  type TooltipProps,
  type TooltipProviderProps,
} from './components/Tooltip.tsx';
export {
  MonthlySeriesChart,
  type MonthlyPoint,
  type MonthlySeriesChartProps,
} from './components/MonthlySeriesChart.tsx';
export { SourceNote, type SourceNoteProps } from './components/SourceNote.tsx';
export {
  PriceRangeBar,
  priceRangePositions,
  type PriceRangeBarProps,
} from './components/PriceRangeBar.tsx';
export {
  LeadAlertForm,
  type LeadAlertFormLabels,
  type LeadAlertFormProps,
  type LeadAlertIntent,
  type LeadAlertResult,
  type LeadAlertValues,
} from './components/LeadAlertForm.tsx';

export * from './seo-a.ts';
export * from './seo-b.ts';
export {
  matchOption,
  TripSearch,
  validateDates,
  type TripSearchLabels,
  type TripSearchOption,
  type TripSearchProps,
  type TripSearchShortcut,
  type TripSearchValue,
} from './components/TripSearch.tsx';
export {
  AvailabilityCalendar,
  SourceBadge,
  StayCard,
  StayPriceBox,
  type AvailabilityCalendarProps,
  type CalendarMonth,
  type PriceRow,
  type SourceKind,
  type StayCardProps,
  type StayPriceBoxProps,
} from './components/StayCards.tsx';

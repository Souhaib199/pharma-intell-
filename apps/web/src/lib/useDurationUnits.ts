import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

import type { DurationUnits } from './format';

/** The reader's own abbreviations for an SLA clock. */
export function useDurationUnits(): DurationUnits {
  const { t } = useTranslation();
  return useMemo(
    () => ({
      min: t('common.unit_min'),
      hour: t('common.unit_hour'),
      day: t('common.unit_day'),
    }),
    [t],
  );
}

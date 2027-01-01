// SPDX-License-Identifier: MIT
//! A readable QR can keep the short exposure hold alive indefinitely.
//! Break it on persistent, severe clipping with a matching AE proposal.

#[derive(Clone, Copy, PartialEq)]
enum Direction {
    Brighter,
    Darker,
}

#[derive(Default)]
pub(crate) struct Guard {
    previous: Option<Direction>,
    recovery: Option<(Direction, u8)>,
}

impl Guard {
    /// Ignore a single transition frame. Requiring a factor-of-two change
    /// keeps ordinary animation content and small AE fluctuations on hold.
    pub(crate) fn keep(
        &mut self,
        recent_hit: bool,
        percentiles: Option<[u8; 3]>,
        current: u64,
        suggested: u64,
    ) -> bool {
        if !recent_hit {
            *self = Self::default();
            return false;
        }
        let extreme = match percentiles {
            Some([_, _, high]) if high <= 12 && suggested / 2 >= current => {
                Some(Direction::Brighter)
            }
            Some([_, mid, high]) if mid >= 96 && high >= 250 && current / 2 >= suggested => {
                Some(Direction::Darker)
            }
            _ => None,
        };
        let repeated = extreme.is_some() && self.previous == extreme;
        self.previous = extreme;
        if repeated {
            // The first correction can still leave the image washed out.
            // Permit up to two more substantial steps in the same direction.
            self.recovery = extreme.map(|direction| (direction, 2));
            return false;
        }
        if let Some((direction, remaining)) = self.recovery.take() {
            let (large, small) = match direction {
                Direction::Brighter => (suggested, current),
                Direction::Darker => (current, suggested),
            };
            if percentiles.is_some()
                && small > 0
                && large.saturating_sub(small) >= small.div_ceil(4)
            {
                if remaining > 1 {
                    self.recovery = Some((direction, remaining - 1));
                }
                return false;
            }
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hold_requires_a_recent_hit_and_ignores_short_transitions() {
        let mut g = Guard::default();
        let dark = Some([0, 1, 12]);
        let bright = Some([0, 96, 250]);
        assert!(!g.keep(false, dark, 1, 2));
        assert!(g.keep(true, dark, 1, 2));
        assert!(g.keep(true, bright, 2, 1));
        assert!(!g.keep(true, bright, 2, 1));
        assert!(g.keep(true, dark, 1, 2));
        assert!(!g.keep(true, dark, 1, 2));
        assert!(g.keep(true, None, 1, 2));
        assert!(g.keep(true, dark, 1, 2));
    }

    #[test]
    fn modest_or_contradictory_changes_stay_locked() {
        let mut g = Guard::default();
        for _ in 0..10 {
            assert!(g.keep(true, Some([0, 0, 13]), 1, 5));
            assert!(g.keep(true, Some([0, 0, 1]), 100, 199));
            assert!(g.keep(true, Some([0, 100, 255]), 199, 100));
            assert!(g.keep(true, Some([0, 24, 255]), 500, 100));
            assert!(g.keep(true, Some([0, 180, 255]), 100, 500));
        }
    }

    #[test]
    fn allow_two_follow_up_steps_without_chasing_a_reversal() {
        let mut g = Guard::default();
        let bright = Some([2, 184, 255]);
        let recovering = Some([2, 80, 250]);
        for _ in 0..2 {
            assert!(g.keep(true, bright, 500, 200));
            assert!(!g.keep(true, bright, 500, 200));
            assert!(!g.keep(true, recovering, 200, 100));
            assert!(!g.keep(true, recovering, 100, 80));
            assert!(g.keep(true, recovering, 80, 40));
        }
        assert!(g.keep(true, bright, 500, 200));
        assert!(!g.keep(true, bright, 500, 200));
        assert!(g.keep(true, recovering, 200, 400));
        assert!(g.keep(true, recovering, 200, 100));
    }
}

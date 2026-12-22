import unittest
from types import SimpleNamespace

from OrientationBar2AFCTrainingTask import (
    BAR_DEFAULT_PARAMS,
    BAR_PARAMETER_GROUPS,
    BAR_STAGE_OPTIONS,
    BAR_TRIAL_LOG_FIELDS,
    OrientationBar2AFCTrainingTask,
    validate_bar_params,
)
from Orientation2AFCTrainingTask import DEFAULT_PARAMS as DOT_DEFAULT_PARAMS
from Orientation2AFCTrainingTask import Orientation2AFCTrainingTask


class FakeStimulus:
    def __init__(self):
        self.draw_count = 0
        self.opacity = None

    def draw(self):
        self.draw_count += 1


class OrientationBarTrainingTests(unittest.TestCase):
    def test_bar_task_has_independent_stage_labels_and_parameters(self):
        self.assertEqual(
            BAR_STAGE_OPTIONS[2],
            "Stage 3 - bar cue plus two bar targets",
        )
        self.assertIn("Cue Bar Length (deg)", BAR_DEFAULT_PARAMS)
        self.assertIn("Choice Bar Width (deg)", BAR_DEFAULT_PARAMS)
        self.assertNotIn("Cue Dot Radius (deg)", BAR_DEFAULT_PARAMS)
        self.assertIn("Choice Dot Center Distance (deg)", BAR_DEFAULT_PARAMS)

        assigned = {
            field
            for fields in BAR_PARAMETER_GROUPS.values()
            for field in fields
        }
        self.assertEqual(set(BAR_DEFAULT_PARAMS), assigned)

    def test_shared_training_features_keep_the_same_defaults(self):
        for field in (
            "Show Post-Trial Teaching Feedback",
            "Trials per Block (N)",
            "Give Feedback First",
            "First Feedback Opacity (0-1)",
            "Reminder After Consecutive Errors (X)",
            "Reminder After Trials (Y)",
            "Reminder Trials (Z)",
            "Use Visual Cue as Fixation Point",
            "Keep Cue Visible During Choice",
            "Gaze-Contingent Stimulus Position",
            "Cue Brightness Level (0-182)",
            "Choice Target Brightness Level (0-182)",
            "Correct Choice Hold Time (ms)",
            "Block Reward Length (s)",
        ):
            self.assertEqual(BAR_DEFAULT_PARAMS[field], DOT_DEFAULT_PARAMS[field])

    def test_bar_task_inherits_the_shared_choice_feedback_logic(self):
        self.assertIs(
            OrientationBar2AFCTrainingTask._run_teaching_feedback,
            Orientation2AFCTrainingTask._run_teaching_feedback,
        )

    def test_bar_task_inherits_fixation_off_and_gaze_contingent_logic(self):
        self.assertIs(
            OrientationBar2AFCTrainingTask._run_stimulus,
            Orientation2AFCTrainingTask._run_stimulus,
        )
        self.assertIs(
            OrientationBar2AFCTrainingTask._cue_center_for_gaze,
            Orientation2AFCTrainingTask._cue_center_for_gaze,
        )

    def test_bar_dimensions_are_validated(self):
        params = BAR_DEFAULT_PARAMS.copy()
        params["Training Stage"] = BAR_STAGE_OPTIONS[2]
        validate_bar_params(params)

        params["Cue Bar Length (deg)"] = params["Cue Bar Width (deg)"]
        with self.assertRaisesRegex(ValueError, "must exceed its width"):
            validate_bar_params(params)

    def test_choice_bar_must_fit_inside_target_window(self):
        params = BAR_DEFAULT_PARAMS.copy()
        params["Training Stage"] = BAR_STAGE_OPTIONS[2]
        params["Choice Bar Length (deg)"] = 5.0
        params["Target Window Radius (deg)"] = 2.0
        with self.assertRaisesRegex(ValueError, "fit inside"):
            validate_bar_params(params)

    def test_horizontal_and_vertical_bar_sizes_swap_axes(self):
        task = OrientationBar2AFCTrainingTask.__new__(
            OrientationBar2AFCTrainingTask
        )
        task.cue_bar_length_x_px = 100.0
        task.cue_bar_length_y_px = 120.0
        task.cue_bar_width_x_px = 20.0
        task.cue_bar_width_y_px = 24.0

        self.assertEqual(
            task._bar_size_px("Horizontal", choice=False),
            (100.0, 24.0),
        )
        self.assertEqual(
            task._bar_size_px("Vertical", choice=False),
            (20.0, 120.0),
        )

    def test_bar_cue_uses_the_gaze_compensated_center(self):
        task = OrientationBar2AFCTrainingTask.__new__(
            OrientationBar2AFCTrainingTask
        )
        task.gaze_contingent_stimulus_position = True
        task.use_visual_cue_as_fixation = False
        task.cue_center_x_px = 10.0
        task.cue_center_y_px = 20.0
        task.fix_x_px = 100.0
        task.fix_y_px = 200.0
        task.scale_x = 0.5
        task.scale_y = 0.25
        task.cue_bar_length_x_px = 100.0
        task.cue_bar_length_y_px = 120.0
        task.cue_bar_width_x_px = 20.0
        task.cue_bar_width_y_px = 24.0
        task.cue_bar_opacity = 0.8
        task.cue_bar_sub = FakeStimulus()
        task.cue_bar_ctl = FakeStimulus()

        task._draw_cue(
            "Horizontal",
            {"x": 103.0, "y": 196.0, "valid": True},
        )

        self.assertEqual(task.cue_bar_sub.pos, (13.0, 16.0))
        self.assertEqual(task.cue_bar_ctl.pos, (6.5, 4.0))
        self.assertEqual(task.cue_bar_sub.size, (100.0, 24.0))
        self.assertEqual(task._current_cue_center_px, (13.0, 16.0))

    def test_stage_3_choice_uses_oriented_bar(self):
        task = OrientationBar2AFCTrainingTask.__new__(
            OrientationBar2AFCTrainingTask
        )
        task.stage = 3
        task.correct_target_opacity = 0.8
        task.scale_x = 0.5
        task.scale_y = 0.5
        task.choice_bar_length_x_px = 100.0
        task.choice_bar_length_y_px = 120.0
        task.choice_bar_width_x_px = 20.0
        task.choice_bar_width_y_px = 24.0
        task.target_positions_px = {"Right": (200.0, 10.0)}
        task.target_bar_sub = {"Right": FakeStimulus()}
        task.target_bar_ctl = {"Right": FakeStimulus()}
        task.target_window_ctl = {"Right": FakeStimulus()}

        task._draw_choice_target("Right", "Right", wrong_opacity=0.1)

        subject_bar = task.target_bar_sub["Right"]
        control_bar = task.target_bar_ctl["Right"]
        self.assertEqual(subject_bar.size, (100.0, 24.0))
        self.assertEqual(subject_bar.pos, (200.0, 10.0))
        self.assertEqual(subject_bar.opacity, 0.8)
        self.assertEqual(control_bar.size, (50.0, 12.0))
        self.assertEqual(subject_bar.draw_count, 1)
        self.assertEqual(task.target_window_ctl["Right"].draw_count, 1)

    def test_stage_4_draws_horizontal_and_vertical_dot_pairs(self):
        params = {**BAR_DEFAULT_PARAMS, "Training Stage": BAR_STAGE_OPTIONS[3]}
        params["Choice Dot Center Distance (deg)"] = 1.5
        task = OrientationBar2AFCTrainingTask.__new__(OrientationBar2AFCTrainingTask)
        task.task_manager = SimpleNamespace(exp_params=params)
        task.win_sub = SimpleNamespace(size=(1920, 1080), color=None)
        task.win_ctl = SimpleNamespace(size=(800, 450), color=None)
        task._build_visuals = lambda: None
        task.update_params()
        task.scale_x = 0.5
        task.scale_y = 0.5
        task.target_pair_sub = {}
        task.target_pair_ctl = {}
        task.target_window_ctl = {}

        for name in ("Right", "Up"):
            task.target_pair_sub[name] = [FakeStimulus(), FakeStimulus()]
            task.target_pair_ctl[name] = [FakeStimulus(), FakeStimulus()]
            task.target_window_ctl[name] = FakeStimulus()
            task._draw_choice_target(name, "Right", wrong_opacity=0.1)

            center_x, center_y = task.target_positions_px[name]
            first, second = task.target_pair_sub[name]
            self.assertEqual([first.draw_count, second.draw_count], [1, 1])
            self.assertAlmostEqual((first.pos[0] + second.pos[0]) / 2, center_x)
            self.assertAlmostEqual((first.pos[1] + second.pos[1]) / 2, center_y)
            width, height = task._feedback_target_size_px(name)
            if name == "Right":
                self.assertAlmostEqual(second.pos[0] - first.pos[0], task.choice_dot_distance_x_px)
                self.assertEqual(first.pos[1], second.pos[1])
                self.assertGreater(width, height)
            else:
                self.assertAlmostEqual(second.pos[1] - first.pos[1], task.choice_dot_distance_y_px)
                self.assertEqual(first.pos[0], second.pos[0])
                self.assertGreater(height, width)

        task._last_orientation_source = "Random"
        row = task._new_trial_data(1, "Horizontal", 0.5)
        self.assertEqual(set(row), set(BAR_TRIAL_LOG_FIELDS))
        self.assertEqual(row["Choice_Target_Style"], "Paired_Dots")
        self.assertEqual(row["Choice_Target_Protocol"], "stage4_paired_dots_v1")
        self.assertEqual(row["Choice_Dot_Center_Distance_deg"], 1.5)

    def test_stage_4_dot_spacing_requires_separate_dots_inside_window(self):
        params = {**BAR_DEFAULT_PARAMS, "Training Stage": BAR_STAGE_OPTIONS[3]}
        params["Choice Dot Center Distance (deg)"] = 2 * params["Target Point Radius (deg)"]
        with self.assertRaisesRegex(ValueError, "greater than twice"):
            validate_bar_params(params)
        params["Choice Dot Center Distance (deg)"] = 4.0
        with self.assertRaisesRegex(ValueError, "Stage 4 paired-dot choice must fit"):
            validate_bar_params(params)

    def test_bar_logs_replace_dot_geometry_fields(self):
        self.assertIn("Cue_Bar_Length_deg", BAR_TRIAL_LOG_FIELDS)
        self.assertIn("Cue_Bar_Width_deg", BAR_TRIAL_LOG_FIELDS)
        self.assertIn("Choice_Bar_Length_deg", BAR_TRIAL_LOG_FIELDS)
        self.assertNotIn("Cue_Dot_Radius_deg", BAR_TRIAL_LOG_FIELDS)
        self.assertIn("Choice_Dot_Center_Distance_deg", BAR_TRIAL_LOG_FIELDS)
        self.assertIn("Choice_Target_Protocol", BAR_TRIAL_LOG_FIELDS)

        task = OrientationBar2AFCTrainingTask.__new__(
            OrientationBar2AFCTrainingTask
        )
        tracker_fields = task._tracker_trial_variable_fields()
        self.assertIn("Cue_Bar_Orientation", tracker_fields)
        self.assertIn("Choice_Bar_Width_deg", tracker_fields)
        self.assertNotIn("Cue_Dot_Arrangement", tracker_fields)

    def test_bar_parameters_load_and_produce_a_complete_trial_row(self):
        params = BAR_DEFAULT_PARAMS.copy()
        params["Training Stage"] = BAR_STAGE_OPTIONS[2]
        params["Trials per Block (N)"] = 10
        task = OrientationBar2AFCTrainingTask.__new__(
            OrientationBar2AFCTrainingTask
        )
        task._locked_trials_per_block = 40
        task.task_manager = SimpleNamespace(exp_params=params)
        task.win_sub = SimpleNamespace(size=(1920, 1080), color=None)
        task.win_ctl = SimpleNamespace(size=(800, 450), color=None)
        task._build_visuals = lambda: None

        task.update_params()
        task._last_orientation_source = "Random"
        trial_data = task._new_trial_data(40, "Horizontal", 0.5)
        next_block_trial = task._new_trial_data(41, "Vertical", 0.5)

        self.assertEqual(task.cue_bar_length_deg, 2.0)
        self.assertEqual(task.choice_bar_width_deg, 0.35)
        self.assertEqual(task.trials_per_block, 40)
        self.assertEqual(params["Trials per Block (N)"], 40)
        self.assertEqual(set(trial_data), set(BAR_TRIAL_LOG_FIELDS))
        self.assertEqual(trial_data["Choice_Target_Style"], "Bars")
        self.assertNotIn("Cue_Dot_Radius_deg", trial_data)
        self.assertEqual(
            (trial_data["Block"], trial_data["Trial_In_Block"]),
            (1, 40),
        )
        self.assertFalse(trial_data["Block_End"])
        task._apply_trial_outcome_to_block(trial_data, "Success")
        self.assertTrue(trial_data["Block_End"])
        self.assertEqual(
            (next_block_trial["Block"], next_block_trial["Trial_In_Block"]),
            (2, 1),
        )
        self.assertFalse(next_block_trial["Block_End"])


if __name__ == "__main__":
    unittest.main()

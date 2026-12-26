# One rev on the model and the drawing: every way tried to break it (ADR-318, ADR-319)

Daniel, 2026-12-24: "It needs to be impossible for a drawing and model Rev to differ (except for clerical Rev, decimal)", "The drawing may
not control any physical attributes of the model", "a drawing must be updated any time a model is revised". Each row is one way tried, what happens now, and the
test that holds it. A new way found gets a row and a test in the same pull request. `tests/test_one_rev_list.py` checks that every test named here exists.
sparkCAD's own side (what the vault refuses, whoever sends it) is in the IAP repo's list, beside its tests.

## 1. The drawing says something else than the model
| # | Way | What happens | Test |
|---|---|---|---|
| 1.1 | Type a size over the model's, or bring one in an older file | The model's size comes back | `test_model_rule.py::test_a_typed_value_in_an_older_file_goes`, `test_overall_sizes_follow.py::test_a_size_typed_over_the_models_goes` |
| 1.2 | Limits typed as two full sizes, then the part grows | They are kept as a distance from the model's size and move with it | `test_model_rule.py::test_limits_follow_the_model` |
| 1.3 | A size, thread or depth in the words round a size | Refused: change it in Fusion | `test_model_rule.py::test_words_round_a_size_hold_no_size` |
| 1.4 | A size in the name of an ordinate; made-up model facts sent to a command | Refused, or left out | `test_model_rule.py::test_no_command_takes_facts_about_the_model` |
| 1.5 | Fewer decimals than the model's size needs | Refused, with the model's size in the message; in an older file the model's own size prints | `test_model_rule.py::test_no_size_is_printed_with_fewer_decimals_than_the_model_needs` |
| 1.6 | Another sheet metal material, or another number in a note SR Drawing wrote | Refused: material comes from Fusion | `test_sheet_metal.py::test_an_unknown_material_is_set_in_fusion_and_an_odd_thickness_is_asked`, `test_sheet_metal.py::test_a_reworded_note_gives_no_other_number_than_the_model` |
| 1.7 | Another weld process or weld quality | Typed by the engineer; after release the next letter | `test_drawing_diff.py::test_a_typed_weld_process_or_quality_is_a_letter` |
| 1.8 | Type another title | The model's comes back with Rebuild | `test_rebuild.py::test_a_typed_title_goes_and_a_note_stays` |
| 1.9 | Change the drawing file outside SR Drawing | Checks says so until Rebuild, which writes everything from the model again | `test_model_rule.py::test_a_file_changed_outside_sr_drawing_is_made_right_by_rebuild` |
| 1.10 | Another part's drawing file in this part's place | Not taken | `test_model_rule.py::test_another_parts_drawing_in_this_parts_place_is_not_taken` |
| 1.11 | A drawing whose title block has another part number | The save stops | `test_rev_letter_rule.py::test_a_drawing_with_another_number_is_not_sent` |
| 1.12 | An outside thread that no note gives | Checks says so (no view shows it) | `test_drawing_diff.py::test_an_outside_thread_nobody_wrote_down_is_said` |

## 2. The model changes and the drawing stays behind
| # | Way | What happens | Test |
|---|---|---|---|
| 2.1 | Change the model, then save the old drawing | The save stops until Rebuild | `test_rebuild.py::test_save_to_vault_asks_fusion_whether_the_model_changed_since` |
| 2.2 | The same, with the design or Fusion closed meanwhile | The save still stops | `test_rebuild.py::test_a_save_in_fusion_still_counts_after_the_design_or_fusion_was_closed` |
| 2.3 | Rebuild, then Undo | The save stops until Rebuild | `test_rebuild.py::test_a_rebuild_is_one_step_to_undo_and_undo_says_the_drawing_is_behind` |
| 2.4 | Change the model while it is being read | Another Rebuild is asked for | `test_rebuild.py::test_a_model_changed_while_it_was_read_needs_another_rebuild` |
| 2.5 | Nobody can say whether the model matches | The save stops | `test_rebuild.py::test_no_save_to_vault_while_nobody_can_say_that_the_model_matches` |
| 2.6 | A hole moves so far that its callout is lost | Listed, and the save stops | `test_rebuild.py::test_a_hole_that_moved_far_is_the_engineers_to_say_and_stops_the_save` |
| 2.7 | Change only the description or the material in Fusion; the file keeps its name | Rebuild and a click bring it in and name it; a drawing that still says the old one is not saved | `test_rebuild.py::test_a_description_or_material_changed_in_fusion_reaches_the_drawing_and_the_file_name_does_not_decide` |
| 2.8 | Change only the description or the part number in Fusion, then save to the vault without a Rebuild | The save stops until Rebuild | `test_rebuild.py::test_save_to_vault_stops_after_only_the_description_changed`, `test_rebuild.py::test_a_stamp_says_whether_the_shape_or_only_the_words_changed` |

## 3. Something physical goes out as a decimal, or without a letter
| # | Way | What happens | Test |
|---|---|---|---|
| 3.1 | Another shape, no New rev | The save stops and gives the letter | `test_same_model_keeps_letter.py::test_a_changed_model_still_takes_a_new_rev_and_says_when_it_is_missing` |
| 3.2 | Another material, BOM part number or quantity on the same shape | Full letter, from sparkCAD | `test_rev_letter_rule.py::test_another_material_on_the_same_shape_takes_the_next_letter` |
| 3.3 | Another tolerance, a fit, a reference size, a toleranced size taken off, the process, a count, a new note | Full letter, with the reason | `test_drawing_diff.py::test_what_takes_a_letter` |
| 3.4 | A size with a tolerance of its own that is hidden | Full letter | `test_drawing_diff.py::test_a_size_with_its_own_tolerance_that_is_hidden` |
| 3.5 | A zero more or less on any size (another row of the tolerance block) | Full letter | `test_drawing_diff.py::test_a_size_with_the_general_tolerance_is_layout_and_decimals_are_not`, `test_drawing_diff.py::test_a_zero_more_or_less_on_any_size_is_a_letter`, `test_drawing_diff.py::test_zeros_on_one_number_of_a_callout_are_a_letter` |
| 3.6 | A toleranced size taken to another side of a hole | Full letter | `test_drawing_diff.py::test_a_toleranced_size_taken_to_another_side_of_a_hole` |
| 3.7 | A note that points at another hole | Full letter | `test_drawing_diff.py::test_a_note_that_points_at_something_else` |
| 3.8 | A thread changed in Fusion on a hole that keeps its size (the STEP file has no threads) | Full letter | `test_drawing_diff.py::test_a_thread_changed_in_fusion` |
| 3.9 | Two threads that change places | Full letter | `test_drawing_diff.py::test_two_threads_that_change_places_are_a_change_and_another_order_is_not` |
| 3.10 | The callout of a threaded hole taken off | Full letter | `test_drawing_diff.py::test_a_callout_that_goes_is_layout_unless_it_gives_a_thread` |
| 3.11 | K factor, bend or flat outline changed, the bent shape the same | Full letter | `test_drawing_diff.py::test_sheet_metal` |
| 3.12 | A note with another number or sign, called spelling | It can't be: full letter | `test_rev_letter_rule.py::test_another_number_or_sign_in_a_note_is_never_spelling` |
| 3.13 | Other words in a note | The engineer says what they mean; the approver sees the old and new words | `test_rev_letter_rule.py::test_only_the_engineer_knows_what_changed_words_mean`, `test_rev_letter_rule.py::test_a_spelling_fix_goes_out_as_a_decimal_and_the_approver_sees_it` |
| 3.14 | Answer "spelling", then change the words again | Asked again | `test_drawing_diff.py::test_the_answer_is_for_exactly_these_words` |
| 3.15 | No released drawing to compare with | Counts as physical: full letter | `test_rev_letter_rule.py::test_without_a_released_drawing_to_compare_with_it_is_a_letter` |
| 3.16 | The engineer's own "Cut file" sketch changed, the solid the same (the STEP file has no sketches) | Full letter | `test_drawing_diff.py::test_the_engineers_own_cut_file_sketch` |
| 3.17 | The grain direction | Full letter | `test_drawing_diff.py::test_sheet_metal` |

## 4. A letter with nothing behind it, or the wrong one
| # | Way | What happens | Test |
|---|---|---|---|
| 4.1 | New rev with nothing changed | Refused; it goes out as a decimal | `test_rev_letter_rule.py::test_nothing_changed_still_keeps_the_letter` |
| 4.2 | A letter used before a roll-back | Skipped, as sparkCAD says | `test_rev_letter_rule.py::test_after_a_roll_back_the_letter_used_before_is_skipped` |
| 4.3 | Take an approved rev off | Refused | `test_same_model_keeps_letter.py::test_remove_rev_takes_the_row_and_its_markers_and_never_an_approved_rev` |
| 4.4 | The letter after Z | AA | `test_rev_letter_rule.py::test_the_letter_after_z` |
| 4.5 | A released drawing opened to look at says DRAFT, NOT RELEASED | It says the released rev; the mark is back when it is changed or copied | `test_view_only.py::test_a_released_rev_does_not_say_draft_until_it_is_changed` |
| 4.6 | A part that is a different part after all keeps the first item's drawing and revision rows | It gets a drawing of its own, and Rebuild never turns the item's into it | `test_existing_drawing.py::test_a_file_that_is_a_different_part_after_all_gets_its_own_drawing`, `test_existing_drawing.py::test_rebuild_in_the_first_items_drawing_never_makes_it_the_new_parts` |
| 4.7 | The right letter with the wrong reason | A plate that got thicker is "the model", not its thread | `test_drawing_diff.py::test_a_changed_model_is_blamed_on_a_thread_only_when_the_thread_changed`, `test_rev_letter_rule.py::test_a_shape_sparkcad_gives_no_words_for_is_said` |

## 5. The files of one save come from two models
| # | Way | What happens | Test |
|---|---|---|---|
| 5.1 | An older PDF beside a newer model | Every PDF names its model's STEP, and no two saves have the same PDF | `test_rev_letter_rule.py::test_every_save_has_its_own_pdf_and_says_what_it_was_made_from` |
| 5.2 | A drawing-only change with a newly written model file | The released model goes again, byte for byte | `test_same_model_keeps_letter.py::test_a_drawing_only_change_sends_the_released_model_again` |
| 5.3 | The model file of an opened drawing is gone | The save stops | `test_open_from_vault.py::test_the_opened_step_missing_later_stops_save_to_vault_plainly` |

## What the engineer can still get wrong
Nobody but the engineer knows what words mean. "Only spelling" for a note that does ask for something else goes out as a decimal, and only the approver, who sees both texts, can stop it.
A tolerance in the words of a note ("KEEP FLAT") counts as words too; one with a number never does.

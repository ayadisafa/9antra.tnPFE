9antra - the PlantUML code of every diagram, in the order of the report (9antra_UML_with_PlantUML_A4.pdf).
Paste a file in plantuml.com, or open it in VS Code with the PlantUML extension (Alt+D).

1_architecture/01_physical.puml                                        Physical architecture
1_architecture/02_logical.puml                                         Logical architecture
2_use_cases/01_0_overview.puml                                         Use cases - Overview: who uses 9antra, and for what
2_use_cases/02_1_registrations_payments.puml                           Use cases - Package "Registrations & payments"
2_use_cases/03_2_programs_classes_professors.puml                      Use cases - Package "Programs, classes & professors"
2_use_cases/04_3_learning_follow_up.puml                               Use cases - Package "Learning follow-up & analysis"
2_use_cases/05_4_communication_ai.puml                                 Use cases - Package "Communication & AI assistants"
2_use_cases/06_5_administration_website_market.puml                    Use cases - Package "Administration, website & market"
3_classes/01_class_1_registrations_payments.puml                       Class diagram (1/7) - Package "Registrations & payments"
3_classes/02_class_2_programs_classes_professors.puml                  Class diagram (2/7) - Package "Programs, classes & professors"
3_classes/03_class_3_learning_follow_up_analysis.puml                  Class diagram (3/7) - Package "Learning follow-up & analysis"
3_classes/04_class_4_communication_ai_assistant.puml                   Class diagram (4/7) - Package "Communication & AI assistant"
3_classes/05_class_5_administration_website_market.puml                Class diagram (5/7) - Package "Administration, website & market"
3_classes/06_class_6_interactions_between_packages.puml                Class diagram (6/7) - Interactions between packages
3_classes/07_class_7_tables_kept_by_the_services.puml                  Class diagram (7/7) - Package "Tables kept by the services"
4_sequences/01_1_01_registration_welcome.puml                          Sequence diagram 1.1 - A candidate registers and is welcomed
4_sequences/02_1_02_payment_reminder.puml                              Sequence diagram 1.2 - The one payment reminder
4_sequences/03_1_03_record_payment.puml                                Sequence diagram 1.3 - Record a payment and place the candidate in a class
4_sequences/04_1_04_payment_proof.puml                                 Sequence diagram 1.4 - A receipt is read and checked
4_sequences/05_1_05_monthly_payments.puml                              Sequence diagram 1.5 - Monthly prices: the month coming, the month owed, the access paused
4_sequences/06_1_06_sessions_done.puml                                 Sequence diagram 1.6 - Sessions done: complete the payment
4_sequences/07_1_07_register_another_program.puml                      Sequence diagram 1.7 - A candidate asks to register in another program
4_sequences/08_1_08_stranger_asks_place.puml                           Sequence diagram 1.8 - Somebody not registered asks for a place (email, WhatsApp, SMS)
4_sequences/09_1_09_one_program_at_a_time.puml                         Sequence diagram 1.9 - One program at a time: held until their class ends, then a class added
4_sequences/10_1_10_next_start_calendar.puml                           Sequence diagram 1.10 - The calendar: which month the second program starts
4_sequences/11_1_11_mode_change.puml                                   Sequence diagram 1.11 - Online or on site, changed by a message
4_sequences/12_2_01_create_class.puml                                  Sequence diagram 2.1 - Create a class and change its dates
4_sequences/13_2_02_class_life_cycle.puml                              Sequence diagram 2.2 - A class's life, checked every minute
4_sequences/14_2_03_empty_class.puml                                   Sequence diagram 2.3 - A class never runs empty
4_sequences/15_2_04_professors_page.puml                               Sequence diagram 2.4 - Professors: who teaches what, their space, a program they ask to teach
4_sequences/16_2_05_absence_request.puml                               Sequence diagram 2.5 - A professor asks to be absent
4_sequences/17_2_06_absence_message.puml                               Sequence diagram 2.6 - An absence written in a message
4_sequences/18_2_07_replacements.puml                                  Sequence diagram 2.7 - A session without its professor: replaced, moved or postponed
4_sequences/19_2_08_professor_sees.puml                                Sequence diagram 2.8 - What professors see about their candidates
4_sequences/20_2_09_more_than_one_role.puml                            Sequence diagram 2.9 - One person, more than one role
4_sequences/21_2_10_before_sessions.puml                               Sequence diagram 2.10 - Before the sessions: countdown, reminder, meeting link
4_sequences/22_2_11_resource_reminder.puml                             Sequence diagram 2.11 - A week without its course file: the professor reminded
4_sequences/23_2_12_programs_documents.puml                            Sequence diagram 2.12 - Programs: their weeks, files, PDFs and videos
4_sequences/24_2_13_job_market.puml                                    Sequence diagram 2.13 - The job market compared with the programs, and suggestions
4_sequences/25_2_14_professor_takes_open_class.puml                    Sequence diagram 2.14 - A professor takes an open class
4_sequences/26_2_15_new_program_level_check_agent.puml                 Sequence diagram 2.15 - A new program gets its level check and its agent
4_sequences/27_3_01_level_check.puml                                   Sequence diagram 3.1 - The level check
4_sequences/28_3_02_weekly_questions.puml                              Sequence diagram 3.2 - The weekly questions, answered "1-B, 2-A"
4_sequences/29_3_03_after_each_session.puml                            Sequence diagram 3.3 - After each session: its questions and the presence sheet
4_sequences/30_3_04_course_question_professor.puml                     Sequence diagram 3.4 - A course question goes to the candidate's professor
4_sequences/31_3_05_learnt_answer.puml                                 Sequence diagram 3.5 - Asked before: answered by itself with the professor's answer
4_sequences/32_3_06_supervise_professors.puml                          Sequence diagram 3.6 - Every conversation with the professors, and a word to warn them
4_sequences/33_3_07_course_files_switch.puml                           Sequence diagram 3.7 - The course files, only once the admin allows them
4_sequences/34_3_08_qr_codes_certificate.puml                          Sequence diagram 3.8 - After the sessions: rating QR code, review QR code, certificate
4_sequences/35_3_09_review_end_of_class.puml                           Sequence diagram 3.9 - The review when a class finishes
4_sequences/36_3_10_drop_out_follow_up.puml                            Sequence diagram 3.10 - Who may drop out, and what to do for them
4_sequences/37_4_01_email_from_candidate.puml                          Sequence diagram 4.1 - An email from a candidate: answered alone or prepared for the admin
4_sequences/38_4_02_whatsapp_sms.puml                                  Sequence diagram 4.2 - A WhatsApp or SMS from a candidate
4_sequences/39_4_03_how_it_works.puml                                  Sequence diagram 4.3 - How things work, answered when asked
4_sequences/40_4_04_cloud_reader.puml                                  Sequence diagram 4.4 - Any question: read by the cloud model, answered only from the facts
4_sequences/41_4_05_compose_reword.puml                                Sequence diagram 4.5 - Write a message: reword, preview, send
4_sequences/42_4_06_about_what_to_say.puml                             Sequence diagram 4.6 - Before answering: about the candidate, what to say
4_sequences/43_4_07_email_templates.puml                               Sequence diagram 4.7 - The automatic emails: change their words, try them, reset them
4_sequences/44_4_08_teach_the_assistant.puml                           Sequence diagram 4.8 - Teach the assistants: answers, facts, pages, and what they know per program
4_sequences/45_4_09_frequent_questions.puml                            Sequence diagram 4.9 - Frequent questions, answered by every assistant within their event
4_sequences/46_4_10_team_chat.puml                                     Sequence diagram 4.10 - The team chat with professors and members
4_sequences/47_4_11_agents_orchestrator.puml                           Sequence diagram 4.11 - The agents and the orchestrator
4_sequences/48_4_12_yasmine_answers.puml                               Sequence diagram 4.12 - Yasmine answers a question
4_sequences/49_4_13_yasmine_writes.puml                                Sequence diagram 4.13 - Yasmine writes and sends: "write to ... winik"
4_sequences/50_4_14_yasmine_guides.puml                                Sequence diagram 4.14 - Yasmine guides: what a page does, and going there
4_sequences/51_4_15_yasmine_changes_system.puml                        Sequence diagram 4.15 - Yasmine changes the system
4_sequences/52_4_16_reminders.puml                                     Sequence diagram 4.16 - Reminders: a timer, the automatic board, kinds, reset
4_sequences/53_4_17_delivery_ways.puml                                 Sequence diagram 4.17 - No email? WhatsApp or SMS instead
4_sequences/54_4_18_yasmine_says_hi.puml                               Sequence diagram 4.18 - The first page of the day: Yasmine says hi, the dashboard says what waits
4_sequences/55_5_01_sign_in.puml                                       Sequence diagram 5.1 - Sign in, forgotten password, who is connected
4_sequences/56_5_02_team_access.puml                                   Sequence diagram 5.2 - A team member and what they may do
4_sequences/57_5_03_settings_live.puml                                 Sequence diagram 5.3 - Settings change at once on every page and device
4_sequences/58_5_04_translations.puml                                  Sequence diagram 5.4 - The application in French and Arabic
4_sequences/59_5_05_website_followed.puml                              Sequence diagram 5.5 - 9antra.tn followed
4_sequences/60_5_06_journal.puml                                       Sequence diagram 5.6 - The journal: what is new in every field taught
4_sequences/61_5_07_social_media.puml                                  Sequence diagram 5.7 - Social media: posts, FAQ carousels, what to post
4_sequences/62_5_08_report_email.puml                                  Sequence diagram 5.8 - The progress report by email
4_sequences/63_5_09_system_backups.puml                                Sequence diagram 5.9 - The System page and the daily copy of the data
4_sequences/64_5_10_data_tables.puml                                   Sequence diagram 5.10 - All the data, in tables
4_sequences/65_5_11_control_room.puml                                  Sequence diagram 5.11 - The Control room: the live map, and a test for everything
4_sequences/66_5_12_test_copy.puml                                     Sequence diagram 5.12 - The test copy: everything testable without the real data
4_sequences/67_5_13_program_recommendations.puml                       Sequence diagram 5.13 - What to add to a program: its recommendations
4_sequences/68_6_01_candidate_journey.puml                             Sequence diagram 6.1 - A candidate's whole journey, across the packages
4_sequences/69_6_02_professor_journey.puml                             Sequence diagram 6.2 - A professor's whole journey, across the packages
4_sequences/70_6_03_what_runs_by_itself.puml                           Sequence diagram 6.3 - What runs by itself, and how often

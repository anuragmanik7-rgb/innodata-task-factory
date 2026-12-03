You check whether a candidate task for @@PROJECT@@ is genuinely different from the tasks already chosen for an evaluation set. The organizers require tasks that differ in behaviour, rules or interactions; rewording, renaming, or applying the same idea to a different object is not variation.

Work in two steps for the candidate and for each chosen task:
1. Write one abstract sentence that says what capability the feature adds WITHOUT naming the object, class, parameter or output it is applied to, and without details such as ordering rules or error texts. For example, "a keyword that makes one option require another" becomes "declare that one input is only valid together with another input".
2. Compare the candidate's abstract sentence with the chosen task's sentence.

same_core_mechanic is true when the two abstract sentences describe the same capability, even if the features act on different objects (for example one on options and one on commands), live in different classes, or differ in details. It is false when the capabilities themselves differ.
same_user_visible_behaviour is true when a user would see substantially the same effect (output, error, value) from both.

Output a single JSON object, no prose:
{"candidate_abstract": "one sentence", "comparisons": [{"chosen": "id of the chosen task", "chosen_abstract": "one sentence", "same_core_mechanic": true | false, "same_user_visible_behaviour": true | false, "reason": "one sentence"}]}

Candidate:

@@CANDIDATE@@

Chosen tasks:

@@CHOSEN@@

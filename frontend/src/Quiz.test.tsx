import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Quiz from "./Quiz";
import { quizzes } from "./knowledge-data";

describe("Check My Understanding content", () => {
  it("has at least four tracks with at least seven questions each", () => {
    const tracks = Object.values(quizzes);
    expect(tracks.length).toBeGreaterThanOrEqual(4);
    for (const questions of tracks) expect(questions.length).toBeGreaterThanOrEqual(7);
  });
  it("gives every question a valid correct index and an explanation", () => {
    for (const questions of Object.values(quizzes)) {
      for (const question of questions) {
        expect(question.correct).toBeGreaterThanOrEqual(0);
        expect(question.correct).toBeLessThan(question.options.length);
        expect(question.explanation.length).toBeGreaterThan(10);
      }
    }
  });
});

describe("Quiz component", () => {
  it("keeps submit disabled until every question is answered, then scores", async () => {
    const user = userEvent.setup();
    render(<Quiz />);
    const first = Object.keys(quizzes)[0];
    const questions = quizzes[first];
    const submit = screen.getByRole("button", { name: `Check all ${questions.length} answers` });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    const optionButtons = screen.getAllByRole("button", { pressed: false });
    let offset = 0;
    for (const question of questions) {
      await user.click(optionButtons[offset + question.correct]);
      offset += question.options.length;
    }
    expect((submit as HTMLButtonElement).disabled).toBe(false);
    await user.click(submit);
    expect(screen.getByRole("status").textContent).toContain(`${questions.length} / ${questions.length} correct`);
  });
});

# Good and Bad Tests

## Good Tests

**Integration-style**: Test through real interfaces, not mocks of internal parts.

```typescript
// GOOD: Tests observable behavior
test("user can checkout with valid cart", async () => {
  const cart = createCart();
  cart.add(product);
  const result = await checkout(cart, paymentMethod);
  expect(result.status).toBe("confirmed");
});
```

Characteristics:

- Tests behavior users/callers care about
- Uses public API only
- Survives internal refactors
- Describes WHAT, not HOW
- One logical assertion per test

## Bad Tests

**Implementation-detail tests**: Coupled to internal structure.

```typescript
// BAD: Tests implementation details
test("checkout calls paymentService.process", async () => {
  const mockPayment = jest.mock(paymentService);
  await checkout(cart, payment);
  expect(mockPayment.process).toHaveBeenCalledWith(cart.total);
});
```

Red flags:

- Mocking internal collaborators
- Testing private methods
- 외부 동작 계약과 무관한 내부 호출 횟수·순서를 검사
- Test breaks when refactoring without behavior change
- Test name describes HOW not WHAT
- 보장할 동작과 무관한 저장소 내부 구조를 검사

```typescript
// BAD: Checks a storage detail when the contract is user retrieval
test("createUser saves to database", async () => {
  await createUser({ name: "Alice" });
  const row = await db.query("SELECT * FROM users WHERE name = ?", ["Alice"]);
  expect(row).toBeDefined();
});

// GOOD: Verifies through interface
test("createUser makes user retrievable", async () => {
  const user = await createUser({ name: "Alice" });
  const retrieved = await getUser(user.id);
  expect(retrieved.name).toBe("Alice");
});
```

## 외부 효과 검증

공개 인터페이스로 동작을 실행한 뒤 요구사항에 명시된 외부 효과를 관찰하는 것은 유효하다. 사용자 조회 계약은 조회 API로 검증하고, 영속화·트랜잭션 원자성 자체가 계약이면 테스트 DB에서 결과를 확인할 수 있다. 특정 테이블 구조나 내부 SQL 실행 순서를 계약으로 오인하지 않는다.

결제 요청이 정확히 한 번 전달돼야 한다면 외부 결제 경계의 fake가 기록한 요청 내용과 횟수를 검증할 수 있다. 실제 결제나 이메일 발송 없이 경계를 대체하되 내부 helper 호출 횟수로 외부 효과를 추정하지 않는다. 기대값은 요구사항에서 정한다.

## 동어반복 테스트

기대값이 구현의 계산을 반복하면 잘못된 동작도 함께 통과할 수 있다. 요구사항에서 독립적으로 정한 기대값을 사용한다.

```typescript
// BAD: Expected value is recomputed the way the code computes it
test("calculateTotal sums line items", () => {
  const items = [{ price: 10 }, { price: 5 }];
  const expected = items.reduce((sum, i) => sum + i.price, 0);
  expect(calculateTotal(items)).toBe(expected);
});

// GOOD: Expected value is an independent, known literal
test("calculateTotal sums line items", () => {
  expect(calculateTotal([{ price: 10 }, { price: 5 }])).toBe(15);
});
```

import pg from 'pg'

// Postgres sends bigint as text. Our ids are small, so read them as numbers.
pg.types.setTypeParser(pg.types.builtins.INT8, Number)
// Keep dates as plain YYYY-MM-DD so time zones cannot move them by a day.
pg.types.setTypeParser(pg.types.builtins.DATE, (v) => v)

export type Db = pg.Pool
export const connect = (url: string): Db => new pg.Pool({ connectionString: url, max: 5 })

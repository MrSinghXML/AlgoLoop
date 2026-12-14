from verify_multi import check,ROOT,Counter,csv,ProcessPoolExecutor
def compare(task):
    day,suite=task
    return check(day,suite)

if __name__=='__main__':
    with ProcessPoolExecutor(2) as pool:
        rows=sum(pool.map(compare,[(f'2026-10-{n}','october') for n in [27,28,29]]+[(f'2026-12-0{n}','holdout') for n in [1,2,3]]),[])
    with (ROOT/'multi-comparison.csv').open(newline='') as f:
        header=next(csv.reader(f))
    with (ROOT/'additional-comparison.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    print(Counter((r[1][5:7],r[2]) for r in rows))
